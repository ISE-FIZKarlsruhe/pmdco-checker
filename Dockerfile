# PMDco Compatibility Check
FROM python:3.11-slim-bookworm

# Java for ROBOT (format conversion); for the FIZ Konclude build: jemalloc, Qt5 and Redland (librdf/raptor/rasqal)
RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-17-jre-headless git \
        libjemalloc2 libqt5core5a libqt5network5 libqt5xml5 libqt5concurrent5 \
        librdf0 libraptor2-0 librasqal3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY checker ./checker
COPY brand ./brand
COPY tools ./tools
COPY data/pmdco ./data/pmdco
COPY data/aos ./data/aos

# fail the build if the Konclude binary for this CPU cannot load its libraries or does not start
RUN K=$(python -c "from checker.config import konclude_binary; print(konclude_binary())") \
    && echo "Konclude: $K" && ! ldd "$K" | grep "not found" \
    && "$K" 2>&1 | grep -q "Konclude - Uni Ulm Parallel Reasoner"

ENV CHECKER_ROOT=/app CHECKER_REPORTS=/reports
VOLUME ["/reports", "/app/data/cache"]
EXPOSE 8000
# behind the reverse proxy: take the client address from X-Forwarded-For, but only from the proxy
# (set FORWARDED_ALLOW_IPS to the proxy's address, or "*" if port 8000 is reachable from the proxy only)
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["uvicorn", "checker.web:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--no-server-header"]
