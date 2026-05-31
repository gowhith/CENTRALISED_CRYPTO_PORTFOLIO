FROM python:3.11-slim

WORKDIR /app

# Copy shared module first
COPY shared /app/shared

# Copy requirements first for caching
COPY services/api-gateway/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY services/api-gateway/app /app/app

# Set Python path
ENV PYTHONPATH=/app:/app/shared

# Expose port
EXPOSE 8000

# Run application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
