FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .
COPY home_assistant.py .
COPY check_applicable_rates.py .
COPY check_billing.py .
USER 65534:65534
EXPOSE 8000
CMD ["python", "server.py"]
