FROM alpine:3.22
RUN apk add --no-cache python3 age zstd
COPY archive.py /archive.py
ENTRYPOINT ["python3", "-I", "/archive.py"]
