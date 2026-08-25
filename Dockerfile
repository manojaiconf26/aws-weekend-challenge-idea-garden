# Idea Garden Agent — Streamlit UI + Strands agent, one image for local / EC2 / Fargate.
FROM python:3.12-slim

# System deps kept minimal.
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8501

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY idea_garden ./idea_garden
COPY pyproject.toml .

# DynamoDB is the intended backend in AWS; override at runtime for local demos.
ENV USE_DYNAMODB=true \
    AWS_REGION=us-west-2

EXPOSE 8501

# Streamlit serves on 0.0.0.0 so it works behind EC2/Fargate/ALB.
CMD ["sh", "-c", "streamlit run idea_garden/app.py --server.port ${PORT} --server.address 0.0.0.0 --server.headless true"]
