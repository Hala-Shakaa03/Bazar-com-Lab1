
FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

EXPOSE 5000

ENV CATALOG_URL=http://catalog:5001
ENV ORDER_URL=http://order:5002

CMD ["python", "app.py"]
