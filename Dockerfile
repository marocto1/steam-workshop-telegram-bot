FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
RUN dpkg --add-architecture i386 && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
      ca-certificates curl python3 python3-pip lib32gcc-s1 lib32stdc++6 libc6-i386 \
      && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/steamcmd && \
    cd /opt/steamcmd && \
    curl -fsSL https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz -o steamcmd.tar.gz && \
    tar -xzf steamcmd.tar.gz && rm steamcmd.tar.gz && \
    chmod +x steamcmd.sh && \
    ./steamcmd.sh +quit

WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt
COPY bot.py .
ENV STEAMCMD_PATH=/opt/steamcmd/steamcmd.sh
CMD ["python3", "bot.py"]
