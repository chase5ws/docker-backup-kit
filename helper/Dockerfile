FROM alpine:3.22
RUN apk add --no-cache python3 age zstd
COPY ark.py /ark.py
ENTRYPOINT ["python3", "-I", "/ark.py"]
