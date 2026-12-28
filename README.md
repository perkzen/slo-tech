# SLO TECH

A ten-second flight across a miniature Slovenia, in the spirit of the *Silicon Valley* opening titles. Sixty-five companies and communities share one river. An illustrated relief map of the country lies in a park until the diggers arrive. Then seven letter-shaped towers go up in its place.

[Download the finished film](https://github.com/perkzen/slo-tech/raw/refs/heads/main/docs/slo-tech.mp4) · MP4 · 1080p · 60 fps

[![The whole city: Triglav and Planica in the north, Piran on the coast, and the red SLO TECH towers](docs/city.webp)](docs/city.webp)

The city, characters, light and camera motion are written in [Blood](https://github.com/anomalyco/blood) and rendered with [Bloodshot](https://github.com/anomalyco/bloodshot). The scene runs at 60 frames per second. Every frame can be rendered independently.

## Start here

Use macOS 15 or newer on Apple Silicon with Xcode Command Line Tools, Git, Make, curl and FFmpeg. For Linux, see [Bloodshot’s headless dependencies](https://github.com/anomalyco/bloodshot/blob/a913ceb3b1b9ba2f5138aa68262e0d5816c2a1fe/docs/setup.md#linux-headless).

```sh
git clone https://github.com/perkzen/slo-tech.git
cd slo-tech
make still FRAME=330
```

Open `renders/frame-330.png`. On the first build, [the setup script](scripts/setup) downloads a pinned Bloodshot checkout and the matching Blood toolchain into `.build/`. Subsequent builds reuse them. [The build script](scripts/build) stages the source there. Edit the files under [src](src).

| Command | Result |
| --- | --- |
| `make` | Compile the film to `target/film` |
| `make test` | Test the bird’s flight and the building site’s timing on the CPU |
| `make verify` | Check all 600 frames with Bloodshot’s verifier |
| `make still FRAME=330` | Render one frame at 1920 × 1080 |
| `make preview` | Render `renders/preview.mp4` at 720p, 30 fps |
| `make render` | Render `renders/slo-tech.mp4` at 1080p, 60 fps |
| `make poster` | Render the full city at 5376 × 2688 |
| `make portrait` | Photograph the bird from the feeder at frame 533 |

The [finished film](docs/slo-tech.mp4) includes audio. New renders are silent by default. To include a local soundtrack you have permission to use, save a ten-second, 48 kHz stereo PCM WAV at `assets/audio/soundtrack.wav`. The Makefile detects it each time you render. Git ignores `assets/audio/` and `renders/`.

## How the title goes up

| Seconds | On site |
| --- | --- |
| 3.63 | First accent. The ground opens from the west and takes the park and its map along |
| 3.94 – 7.49 | Seven concrete shells climb a storey on every half beat, under white waffle decks |
| 6.49, 6.85, 7.21 | S, L and O turn red |
| 7.92, 8.10, 8.28, 8.46 | T, E, C and H turn red on the last drum fill |
| 8.64 | The parakeet lands |

`dig_time` and `roof_hit` in [title.blood](src/city/title.blood) set these cues. `make test` checks that the map and every digger are clear before a letter comes up, that no machine drives into the bus stop, and that each red deck breaks through on its drum hit.

## Add a company

The tools need [uv](https://docs.astral.sh/uv/). They fetch their own Python packages.

1. Cut the sign from the company’s own SVG or transparent PNG. This writes `assets/logos/acme.glb`.

   ```sh
   uv run tools/make_sign.py acme ~/Downloads/acme.svg
   ```

2. Give it a building. `studio` returns the middle of the roof, so props can sit on it. Add this at the end of `members` in [members.blood](src/city/members.blood). The hills west of Agilcon are open:

   ```blood
   let office = Office { w: 2.7, d: 1.5, floors: 4, wall: PAPER, style: 2, plant: false }
   let roof = b.studio(mut g, "acme", v(-41.4, 0.046, 0.4), office, Plaque { height: 0.76 })?
   b.word(ROOF, bloodshot.Transform3D.at(roof), text("ŽIVJO"), 0.4)
   ```

3. Run `make still FRAME=0` and look at the left edge, then add the source to [the credits](docs/artwork.md).

## Change the film

| Where | What to edit |
| --- | --- |
| [src/main.blood](src/main.blood) | Timeline, duration and command-line options |
| [src/scene.blood](src/scene.blood) | City assembly, lighting, shutter and grading |
| [src/animation](src/animation) | Camera path, timing, traffic and the building site’s motion |
| [src/characters](src/characters) | Parakeet, diggers, dragon and rooftop mascots |
| [src/city](src/city) | Districts, landmarks, company offices, the relief map, the site and the title |
| [src/geometry](src/geometry) | Materials, lettering, sign loading and reusable shapes |
| [assets](assets) | Self-contained glTF models and two local textures |
| [tools](tools) | Scripts that make the signs, terrain and alphabet |

One model unit represents roughly ten metres. Positive X points east and positive Z points south, so the flight crosses the map from west to east. Each sign mesh has unit width and retains its own aspect ratio. The poster camera brings events from different parts of the shot together.

After changing the bird or the view behind it, run `make portrait` and copy `renders/portrait.png` to `assets/textures/snapshot.png`. The feeder prints that picture at the end.

## The jokes, explained

<details>
<summary>Spoilers for everyone who did not grow up in Slovenia</summary>

- **The map.** Every region gets its cliché: a pair of Carniolan sausages near Kranj, dice for the casinos of Nova Gorica, the olm leaving its cave at Postojna, a Lipizzaner, a Kočevje bear, the world’s oldest vine in Maribor, a stork in Prekmurje, the gold stars of the counts of Celje, and Trbovlje’s chimney. At 360 m, it is [the tallest in Europe](https://en.wikipedia.org/wiki/Trbovlje_Power_Station).
- **6 ČRNUČE 2 min.** The number 6 is always two minutes away. For one hopeful second the board says one.
- **src/ and dist/.** SRC runs its build as a cable car.
- **The wooden horse.** Viris breaks into companies for a living, with permission. Somebody left the castle a present.
- **The giant battery.** n·gen’s battery replaced the old chimney. It gains a notch on every beat and is full when the title is.
- **The queue on Triglav.** Every Slovenian is supposed to climb it once. Zlatorog, the white chamois with golden horns, watches from the shoulder.
- **254,5 m.** The men’s ski flying world record, [set at Planica](https://www.nc-planica.si/en/activities/ski-jumping/) in March 2025.
- **46,6 km.** The entire Slovenian coast. Bring a small towel.
- **KOPER +45 min.** The train is late. The viaduct is Solkan’s, whose main span is the longest stone arch on any railway.
- **v1.0.** The oldest wooden wheel ever found, about 5,200 years old, came out of the marsh south of Ljubljana.
- **77.** Luka Dončić’s number, on the roof of a company that counts basketball points.
- **BUREK 0–24.** Dinner after the last bus.
- **MALICA.** The lunch break. The crane can wait.
- **One digs, five watch.** Every roadworks.
- **GRADBENO DOVOLJENJE 2019–2026.** The building permit, from application to stamp. The hoardings say “We are building for you” and “Thank you for your understanding”.
- **The golden statue.** Dig anywhere in Ljubljana and you find Roman Emona. Then the archaeologists come.
- **The shaggy one with horns.** A kurent, who chases winter away around Ptuj.
- **s.p.** A sole trader, the legal form of half the industry, working from a garage.
- **OBVOZ.** Detour. The cyclists do not need it.
- **Also in town.** A cream cake from Bled, painted beehives, a double hayrack, Lipizzaners with one dark foal, a wind rattle above the vines and a brown bear.
- **Easter eggs.** Twelve, painted, all visible at some point in the flight.

Most roofs also play on the company below: LeanIX leans, Viaduct has a viaduct, HYCU keeps two backups of its own office, Flowout’s boat pumps the river out behind it, Inova IT’s car always has a signal, sference has a sphere, and Trivial Group has a quiz wheel.

</details>

See [artwork and credits](docs/artwork.md) for all 65 references, sources and colours. This is an independent creative project. The locations and rooftop jokes are fictional. Company marks and artwork belong to their respective owners. Logo courtesy of Sunrise Robotics.
