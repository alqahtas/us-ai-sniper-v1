"""Read-only MT5 demo research export; never submits or manages orders."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
from collections.abc import Mapping

UTC=timezone.utc
TICK_FIELDS=('time_msc','time','bid','ask','last','volume','flags','volume_real')
RATE_FIELDS=('time','open','high','low','close','tick_volume','spread','real_volume')
class DemoRequiredError(RuntimeError): pass
class ConnectionError(RuntimeError): pass
class ProviderDataError(RuntimeError): pass
class InvalidDataError(RuntimeError): pass

def utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('A timezone-aware date is required')
    return value.astimezone(UTC)

def plain(value):
    return value.item() if hasattr(value,'item') else value

def row_dict(row):
    if isinstance(row,Mapping): data=dict(row)
    elif hasattr(row,'_asdict'): data=row._asdict()
    elif getattr(getattr(row,'dtype',None),'names',None): data={k:row[k] for k in row.dtype.names}
    else: raise InvalidDataError('Unsupported provider row')
    return {str(k):plain(v) for k,v in data.items()}

def require_demo(mt5):
    account=mt5.account_info()
    mode=getattr(account,'trade_mode',None)
    expected=getattr(mt5,'ACCOUNT_TRADE_MODE_DEMO',None)
    if expected is None or account is None or not isinstance(mode,int) or isinstance(mode,bool) or mode!=expected:
        raise DemoRequiredError('An explicitly verified demo account is required')
    return account

def chunks(start,end):
    while start<end:
        right=min(start+timedelta(days=1),end)
        yield start,right
        start=right

def tick_valid(row):
    return all(isinstance(row.get(k),(int,float)) and math.isfinite(row[k]) and row[k]>0 for k in ('bid','ask')) and row['ask']>=row['bid'] and isinstance(row.get('time_msc'),int)

def identity(row):
    # Full provider identity, not just a timestamp: several ticks can share one ms.
    return tuple(sorted(row.items()))

def collect(mt5, *, terminal_path, symbol, start, end, output):
    start,end=utc(start),utc(end)
    if end<=start: raise ValueError('end must follow start')
    if not symbol or not isinstance(symbol,str):raise ValueError('Exact symbol required')
    output=Path(output)
    if output.exists() and any(output.iterdir()):raise ValueError('Use a new empty output directory')
    metadata=None
    try:
        if not mt5.initialize(str(terminal_path),timeout=60000):raise ConnectionError('Terminal initialization failed')
        terminal=mt5.terminal_info()
        if terminal is None or not getattr(terminal,'connected',False):raise ConnectionError('Existing terminal is not connected')
        account=require_demo(mt5)
        context=tuple(getattr(account,k,None) for k in ('login','server','currency'))
        def verify_context():
            current=require_demo(mt5)
            if tuple(getattr(current,k,None) for k in ('login','server','currency'))!=context:
                raise DemoRequiredError('Connected demo account changed during export')
        info=mt5.symbol_info(symbol)
        if info is None:raise ProviderDataError('Exact symbol unavailable; no alternate symbol selected')
        specs=row_dict(info)
        if specs.get('name',symbol)!=symbol:raise InvalidDataError('Provider returned another symbol')
        output.mkdir(parents=True,exist_ok=True)
        metadata=dict(status='collecting',read_only=True,execution_enabled=False,symbol=symbol,
            requested_start_utc=start.isoformat(),requested_end_utc_exclusive=end.isoformat(),
            provider='connected MT5 terminal',account={k:plain(getattr(account,k,None)) for k in ('trade_mode','server','currency','balance','equity','margin','margin_free','leverage')},
            symbol_specifications=specs,tick_rows=0,m15_rows=0,invalid_ticks=0,boundary_duplicates_removed=0,max_tick_gap_ms=0,m15_discontinuities=0,
            empty_tick_chunks=[],empty_m15_chunks=[],coverage_guaranteed=False,
            history_limit_note='Terminal/broker availability and chart history limits can truncate data; empty windows are not proof of market closure.',
            cost_note='Symbol specifications do not establish commissions or realized execution slippage.')
        previous_tick=None; boundary_seen=set(); previous_rate=None; previous_rate_identity=None
        end_ms=int(end.timestamp()*1000);start_ms=int(start.timestamp()*1000)
        with (output/'ticks.csv').open('w',newline='',encoding='utf-8') as tf,(output/'m15.csv').open('w',newline='',encoding='utf-8') as rf:
            tw=csv.DictWriter(tf,fieldnames=TICK_FIELDS,extrasaction='ignore');tw.writeheader()
            rw=csv.DictWriter(rf,fieldnames=RATE_FIELDS,extrasaction='ignore');rw.writeheader()
            for left,right in chunks(start,end):
                verify_context()
                raw=mt5.copy_ticks_range(symbol,left,right,mt5.COPY_TICKS_ALL)
                verify_context()
                if raw is None:raise ProviderDataError('Tick history request failed')
                if len(raw)==0:metadata['empty_tick_chunks'].append([left.isoformat(),right.isoformat()])
                next_boundary=set();boundary_ms=int(right.timestamp()*1000)
                for item in raw:
                    row=row_dict(item)
                    if not tick_valid(row):metadata['invalid_ticks']+=1;continue
                    t=row['time_msc']
                    if not start_ms<=t<end_ms:continue
                    if t<int(left.timestamp()*1000) or t>boundary_ms:raise InvalidDataError('Tick outside requested chunk')
                    key=identity(row)
                    if t==int(left.timestamp()*1000) and key in boundary_seen:
                        metadata['boundary_duplicates_removed']+=1;continue
                    if previous_tick is not None and t<previous_tick:raise InvalidDataError('Tick times decrease')
                    if previous_tick is not None:metadata['max_tick_gap_ms']=max(metadata['max_tick_gap_ms'],t-previous_tick)
                    tw.writerow(row);metadata['tick_rows']+=1;previous_tick=t
                    if metadata['tick_rows']==1:metadata['first_tick_ms']=t
                    metadata['last_tick_ms']=t
                    if t==boundary_ms:next_boundary.add(key)
                boundary_seen=next_boundary
                verify_context()
                raw=mt5.copy_rates_range(symbol,mt5.TIMEFRAME_M15,left,right)
                verify_context()
                if raw is None:raise ProviderDataError('M15 history request failed')
                if len(raw)==0:metadata['empty_m15_chunks'].append([left.isoformat(),right.isoformat()])
                for item in raw:
                    row=row_dict(item);t=row.get('time')
                    if not isinstance(t,int):raise InvalidDataError('Invalid bar timestamp')
                    if t<int(left.timestamp()) or t>int(right.timestamp()):raise InvalidDataError('M15 bar outside requested chunk')
                    if t<int(start.timestamp()) or t+900>int(end.timestamp()):continue
                    if t%900:raise InvalidDataError('M15 bar not on UTC quarter hour')
                    prices=[row.get(k) for k in ('open','high','low','close')]
                    if not all(isinstance(v,(int,float)) and math.isfinite(v) and v>0 for v in prices) or not row['low']<=min(row['open'],row['close'])<=max(row['open'],row['close'])<=row['high']:
                        raise InvalidDataError('Invalid OHLC')
                    key=identity(row)
                    if t==previous_rate:
                        if key!=previous_rate_identity:raise InvalidDataError('Conflicting duplicate bar')
                        continue
                    if previous_rate is not None and t<previous_rate:raise InvalidDataError('Bar times decrease')
                    if previous_rate is not None and t-previous_rate!=900:metadata['m15_discontinuities']+=1
                    rw.writerow(row);metadata['m15_rows']+=1;previous_rate=t;previous_rate_identity=key
                # Keep an explicit checkpoint; a failed export is never called complete.
                (output/'metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        verify_context()
        metadata['status']='exported_available_history'
        metadata['empty_export']=not metadata['tick_rows'] or not metadata['m15_rows']
        metadata['sha256']={name:hashlib.sha256((output/name).read_bytes()).hexdigest() for name in ('ticks.csv','m15.csv')}
        (output/'metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        return metadata
    except Exception as exc:
        if metadata is not None:
            metadata['status']='failed_partial_export';metadata['error_type']=type(exc).__name__
            (output/'metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        raise
    finally:
        # Also releases a partially initialized connection; never closes the terminal app.
        mt5.shutdown()

def verify_existing_windows_terminal(path):
    if sys.platform!='win32':raise RuntimeError('This collector requires the user Windows MT5 host')
    target=Path(path).resolve()
    if not target.is_file():raise RuntimeError('Terminal executable not found')
    command="@(Get-Process terminal64 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Path) | ConvertTo-Json -Compress"
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],capture_output=True,text=True,check=True)
    paths=json.loads(result.stdout or '[]');paths=[paths] if isinstance(paths,str) else paths or []
    if not any(str(Path(p).resolve()).casefold()==str(target).casefold() for p in paths if p):
        raise RuntimeError('Open and connect the specified MT5 terminal before collection')

def parse_time(text):
    return utc(datetime.fromisoformat(text.replace('Z','+00:00')))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--terminal',required=True);p.add_argument('--symbol',required=True)
    p.add_argument('--start',required=True,type=parse_time);p.add_argument('--end',required=True,type=parse_time)
    p.add_argument('--output',required=True)
    a=p.parse_args();verify_existing_windows_terminal(a.terminal)
    import MetaTrader5 as mt5
    result=collect(mt5,terminal_path=a.terminal,symbol=a.symbol,start=a.start,end=a.end,output=a.output)
    print(json.dumps({k:result[k] for k in ('status','symbol','tick_rows','m15_rows','empty_export')},ensure_ascii=False))
if __name__=='__main__':main()
