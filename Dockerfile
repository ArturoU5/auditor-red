FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Usuario sin privilegios: el contenedor no corre como root
RUN useradd --create-home --uid 1000 auditor
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY config/ config/
RUN mkdir -p reportes logs && chown -R auditor:auditor /app

USER auditor
ENTRYPOINT ["python", "src/monitor.py"]
CMD ["--salida", "/app/reportes"]
