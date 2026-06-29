DOCKER ?= docker
DOCKER_IMAGE ?= cr.yandex/crp68nk5biq0prpv06jl/example/application
DOCKER_TAG ?= latest

docker-build:
	$(DOCKER) build -t $(DOCKER_IMAGE):$(DOCKER_TAG) .

docker-push: docker-build
	$(DOCKER) push $(DOCKER_IMAGE):$(DOCKER_TAG)
