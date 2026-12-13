FROM python:3.12-slim
WORKDIR /app
COPY bonawal_app.py bonawal_smoke.py bonawal_store.py bonawal_status.py bonawal_scheduler.py .
USER 65534
EXPOSE 8080
CMD ["python", "-u", "bonawal_app.py"]

