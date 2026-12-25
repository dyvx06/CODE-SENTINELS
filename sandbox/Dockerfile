FROM python:3.13-slim
RUN pip install --no-cache-dir pytest==9.2.0
COPY runner.py /runner.py
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 COLUMNS=60
USER 65534:65534
ENTRYPOINT ["python", "-I", "/runner.py"]
