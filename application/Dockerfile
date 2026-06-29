# Build
FROM ubuntu:24.04 AS build
ENV DEBIAN_FRONTEND=noninteractive

RUN --mount=type=cache,sharing=private,target=/var/cache/apt \
    --mount=type=tmpfs,target=/tmp \
    apt-get update \
    && apt-get install -y --no-install-recommends golang tzdata ca-certificates \
    && apt-get clean all

# Set working directory
WORKDIR /app/build

# Copy application sources
COPY app app

# Build application
RUN --mount=type=cache,sharing=private,target=/root/go \
    --mount=type=tmpfs,target=/tmp \
    cd app/src/cli/sample/ && go build .

# Run
FROM ubuntu:24.04

RUN --mount=type=cache,sharing=private,target=/var/cache/apt \
    --mount=type=tmpfs,target=/tmp \
    apt-get update \
    && apt-get install -y --no-install-recommends tzdata ca-certificates \
    && apt-get clean all

EXPOSE 8080

COPY --from=build /app/build/app/src/cli/sample/sample /opt/sample/sample

USER ubuntu
WORKDIR /opt/sample
ENTRYPOINT ["/opt/sample/sample"]
