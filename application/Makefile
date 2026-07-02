DOCKER ?= docker
DOCKER_REGISTRY ?= cr.yandex/crp68nk5biq0prpv06jl
DOCKER_IMAGE_APP ?= $(DOCKER_REGISTRY)/example/application
DOCKER_IMAGE_HISTORICAL_DATA ?= $(DOCKER_REGISTRY)/example/historical-data
DOCKER_TAG ?= latest

docker-build: docker-build-app docker-build-historical-data

all: docker-build docker-push

docker-build-historical-data:
	$(DOCKER) build -t $(DOCKER_IMAGE_HISTORICAL_DATA):$(DOCKER_TAG) historical-data

docker-build-app:
	$(DOCKER) build -t $(DOCKER_IMAGE_APP):$(DOCKER_TAG) app

docker-push: docker-push-app docker-push-historical-data

docker-push-app: docker-build-app
	$(DOCKER) push $(DOCKER_IMAGE_APP):$(DOCKER_TAG)

docker-push-historical-data: docker-build-historical-data
	$(DOCKER) push $(DOCKER_IMAGE_HISTORICAL_DATA):$(DOCKER_TAG)
