FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml /app/
COPY ha_api /app/ha_api
RUN pip install --no-cache-dir .
EXPOSE 8010
COPY run.py /app/run.py
CMD ["python", "/app/run.py"]
