FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml /app/
COPY ha_api /app/ha_api
RUN pip install --no-cache-dir .
# go2rtc carries the live video. Pinned, and checked against the digests of the official release.
RUN set -eu; arch="$(dpkg --print-architecture)"; \
    case "$arch" in \
      amd64) sum=1929e3f41bbb9dae76e0180a25271f019c66e291aef316e225fd044fbb51686c ;; \
      arm64) sum=876cb62cd9140e8bb21db02b4539d44aed5b565bc24996cb94f8b9e87ea035f0 ;; \
      *) echo "unsupported: $arch"; exit 1 ;; \
    esac; \
    python -c "import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], '/usr/local/bin/go2rtc')" \
      "https://github.com/AlexxIT/go2rtc/releases/download/v1.11.0/go2rtc_linux_$arch"; \
    echo "$sum  /usr/local/bin/go2rtc" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/go2rtc
EXPOSE 8010
COPY run.py /app/run.py
CMD ["python", "/app/run.py"]
