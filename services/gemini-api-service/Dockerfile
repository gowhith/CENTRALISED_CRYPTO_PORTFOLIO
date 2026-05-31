FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY services/gemini-api-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared modules
COPY shared /app/shared

# Copy application
COPY services/gemini-api-service/app /app/app

# Set Python path
ENV PYTHONPATH=/app

# Run the application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8004"]
