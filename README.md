# SLO TECH

A ten-second flight across a miniature Slovenian tech scene. A parakeet peels off a rooftop sign, crosses the river district and lands at a camera-equipped feeder. Seven buildings rise one letter at a time. Look inside the **O** for the island church.

[Download the finished film](https://github.com/perkzen/slo-tech/raw/refs/heads/main/docs/slo-tech.mp4) · MP4 · 1080p · 60 fps · 66 MB

[![The SLO TECH skyline with the river, rooftop companies and red title towers](docs/city.webp)](docs/city.webp)

The city, characters, light and camera motion are written in [Blood](https://github.com/anomalyco/blood) and rendered with [Bloodshot](https://github.com/anomalyco/bloodshot). The scene runs at 60 frames per second. Every frame can be rendered independently.

## Start here

Use macOS 15 or newer on Apple Silicon with Xcode Command Line Tools, Git, Make, curl and FFmpeg. For Linux, see [Bloodshot’s headless dependencies](https://github.com/anomalyco/bloodshot/blob/a913ceb3b1b9ba2f5138aa68262e0d5816c2a1fe/docs/setup.md#linux-headless).

```sh
git clone https://github.com/perkzen/slo-tech.git
cd slo-tech
make still FRAME=448
```

Open `renders/frame-448.png`. On the first build, [the setup script](scripts/setup) downloads a pinned Bloodshot checkout and the matching Blood toolchain into `.build/`. Subsequent builds reuse them. [The build script](scripts/build) stages the source there. Edit the files under [src](src).

| Command | Result |
| --- | --- |
| `make` | Compile the film to `target/film` |
| `make test` | Test the bird’s flight, wing joints, logo alignment and shutter timing on the CPU |
| `make verify` | Check all 600 frames with Bloodshot’s verifier |
| `make still FRAME=448` | Render one frame at 1920 × 1080 |
| `make preview` | Render `renders/preview.mp4` at 720p, 30 fps |
| `make render` | Render `renders/slo-tech.mp4` at 1080p, 60 fps |
| `make poster` | Render the full city at 5376 × 2688 |
| `make portrait` | Photograph the bird from the feeder at frame 533 |

The [finished film](docs/slo-tech.mp4) includes audio. New renders are silent by default. To include a local soundtrack you have permission to use, save a ten-second, 48 kHz stereo PCM WAV at `assets/audio/soundtrack.wav`. The Makefile detects it each time you render. Git ignores `assets/audio/` and `renders/`.

## Change the film

| Where | What to edit |
| --- | --- |
| [src/main.blood](src/main.blood) | Timeline, duration and command-line options |
| [src/scene.blood](src/scene.blood) | City assembly, lighting, shutter and grading |
| [src/animation](src/animation) | Camera path, timing, traffic and motion |
| [src/characters](src/characters) | Bird, wing joints, feeder, dragon and rooftop cameos |
| [src/city](src/city) | Streets, neighbourhoods, landmarks and title towers |
| [src/geometry](src/geometry) | Materials, lettering, sign loading and reusable shapes |
| [assets](assets) | Self-contained glTF models and two local textures |

One model unit represents roughly ten metres. Positive Y points up. Each sign mesh has unit width and retains its own aspect ratio. The poster camera brings several moments together and moves the startup offices from the title plot to the south bank.

### Try a small edit

Run `make still FRAME=192` to see Extra.dev above the dragon. In [river_offices](src/city/riverside.blood), change the three colours in the `pixel` array and render the same frame again. The seats sit relative to the roof returned by `b.studio`, so moving the office moves them too.

For a second angle, `make still FRAME=353` shows Memo AI and Kismo behind the parakeet. Their notebook and telescope live in [launch_neighbours](src/city/offices.blood). After a change to the bird or its timing, run `make test verify` before rendering the full shot.

See [artwork and credits](docs/artwork.md) for all 36 references, sources and colours. This is an independent creative project. Company marks and artwork belong to their respective owners. Logo courtesy of Sunrise Robotics.
