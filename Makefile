# All paths below are relative to the project root.
.PHONY: setup build verify test preview render poster still portrait
.DEFAULT_GOAL := build

SOURCES := $(wildcard src/*.blood src/*/*.blood)
FILM := target/film
AUDIO := $(if $(wildcard assets/audio/soundtrack.wav),--set SOUNDTRACK=true,)
RUN := ./$(FILM) $(AUDIO)
VIDEO := --scale 1 --preset print --backend ffmpeg --shutter-deg 180
FRAME ?= 535

setup: .build/ready

.build/ready: scripts/setup
	./scripts/setup

build: $(FILM)

$(FILM): .build/ready scripts/build $(SOURCES) src $(wildcard src/*/)
	./scripts/build

verify: build
	$(RUN) --lint

test: build
	./.build/bloodshot/scripts/bloodshot test --only /slotech/ --engine vm

renders:
	mkdir -p renders

preview: build | renders
	BLOODSHOT_SPP=10 BLOODSHOT_BOUNCES=3 $(RUN) $(VIDEO) --size 1280x720 --fps 30 --crf 17 --render renders/preview.mp4

render: build | renders
	BLOODSHOT_SPP=48 BLOODSHOT_BOUNCES=4 $(RUN) $(VIDEO) --size 1920x1080 --fps 60 --crf 14 --render renders/slo-tech.mp4

still: build | renders
	BLOODSHOT_SPP=24 BLOODSHOT_BOUNCES=3 $(RUN) --size 1920x1080 --scale 1 --still renders/frame-$(FRAME).png --at f$(FRAME)

poster: build | renders
	BLOODSHOT_SPP=80 BLOODSHOT_BOUNCES=4 $(RUN) --size 5376x2688 --scale 1 --set POSTER=true --still renders/poster.png --at f535

portrait: build | renders
	BLOODSHOT_SPP=220 BLOODSHOT_BOUNCES=4 $(RUN) --size 880x880 --scale 1 --set PORTRAIT=true --still renders/portrait.png --at f533
