FROM python:3.11.11-alpine3.20

WORKDIR /app
COPY tools/requirements.txt /app/tools/requirements.txt
RUN pip install --no-cache-dir -r /app/tools/requirements.txt
COPY . .

ENTRYPOINT ["python", "/app/tools/import-conf.py"]
