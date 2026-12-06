FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends less git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/click

COPY data/repository/click/ /opt/click/
RUN git -C /opt/click -c core.autocrlf=false reset --hard HEAD

RUN python -m pip install --no-cache-dir pytest \
    && python -m pip install --no-cache-dir -e .

CMD ["python", "-m", "pytest", "tests", "-q"]
