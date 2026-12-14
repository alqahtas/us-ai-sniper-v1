FROM python:3.12-slim
WORKDIR /app
RUN mkdir -p /data && chown 65534:65534 /data
COPY bonawal_app.py bonawal_smoke.py bonawal_store.py bonawal_status.py bonawal_scheduler.py bonawal_research_context.json .
USER 65534
EXPOSE 8080
CMD ["python", "-u", "bonawal_app.py"]


