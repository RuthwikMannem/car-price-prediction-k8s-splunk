FROM python:3.8-bullseye
ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential gfortran libatlas-base-dev libblas-dev liblapack-dev ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip install --upgrade pip setuptools wheel && pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8081
CMD ["gunicorn","-b","0.0.0.0:8081","app:app","--workers","1","--threads","4"]
