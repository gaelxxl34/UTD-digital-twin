# Putting the simulation on the WordPress site

Written for: whoever administers the WordPress site.

The simulation is a plain static web page. There is no build step, no server code and no
database — it is five files that a browser downloads and runs. That is what makes it safe to
drop into WordPress: WordPress never has to run any of it, it only has to serve the files and
show them inside an `<iframe>`.

## The five files

Everything lives in the `site/` folder:

| File | Size | What it is |
|---|---|---|
| `index.html` | 138 KB | the whole viewer and simulation |
| `world.glb` | 1.0 MB | the buildings, roads, trees and water |
| `graph.json` | 236 KB | the road network the cars drive on, with each road's measured kerb line |
| `extras.json` | 113 KB | trees, lamps, bus stops, building names |
| `car.glb` | 80 KB | the car model every agent is drawn with |

They must stay together in one folder, and `index.html` must sit alongside the other four.
About 1.4 MB loads once, then the page is self-contained.

## Step 1 — publish the files

The files are published by GitHub Pages, from the `site/` folder of this repository, to:

```
https://gaelxxl34.github.io/UTD-digital-twin/
```

A push to the `main` branch republishes the site automatically — see
`.github/workflows/pages.yml`. Nothing is built; the files are uploaded exactly as they are.

Open that address directly in a browser first. If the simulation loads there, the embed will
work. If it does not, nothing further down will help — fix this step first.

> **Why not the WordPress Media Library?** WordPress rejects `.glb` and `.json` uploads, and it
> renames and scatters files across date folders, which breaks the page. Serving them from
> GitHub Pages avoids all of that, and keeps the WordPress server doing nothing but showing an
> `<iframe>`.
>
> If you ever want them on the WordPress server instead, upload the whole `site/` folder by
> FTP/SFTP or your host's File Manager to `/wp-content/uploads/utd-twin/` and change the `src`
> below to `/wp-content/uploads/utd-twin/index.html`. Everything else is unchanged.

## Step 2 — embed it in a page

Edit the WordPress page, add a **Custom HTML** block, and paste:

```html
<iframe
  src="https://gaelxxl34.github.io/UTD-digital-twin/"
  title="UT Dallas digital twin: live traffic simulation"
  width="100%"
  height="700"
  style="width:100%;height:700px;border:0;border-radius:12px;display:block"
  loading="lazy"
  allow="fullscreen"
  allowfullscreen></iframe>
```

Give it room — the controls and the agent inspector need roughly 420 px of height before they
start to crowd each other, so do not go below that.

If you would rather it keep its shape on phones instead of staying 700 px tall, use this
instead:

```html
<div style="position:relative;width:100%;aspect-ratio:16/10;min-height:420px">
  <iframe
    src="https://gaelxxl34.github.io/UTD-digital-twin/"
    title="UT Dallas digital twin: live traffic simulation"
    style="position:absolute;inset:0;width:100%;height:100%;border:0;border-radius:12px"
    loading="lazy"
    allow="fullscreen"
    allowfullscreen></iframe>
</div>
```

If your theme strips `<iframe>` from the editor, use a shortcode plugin such as "iframe", or put
the same markup in a page template.

## Step 3 (optional) — set it up for your page

Add options to the end of the `src` URL:

```
https://gaelxxl34.github.io/UTD-digital-twin/?cars=400&risk=6&autoplay=1&panel=0
```

| Option | Does what | Default |
|---|---|---|
| `cars=N` | how many agents to start with, 0–1000 | 250 |
| `risk=N` | percentage of risk-taking drivers, 0–25 | 5 |
| `autoplay=1` | skip the start screen and run straight away | off |
| `panel=0` | hide the control panel, leaving just the city | shown |

Leave `autoplay` off for a normal page. The start screen exists so that a visitor scrolling past
does not silently spend their battery on a 3D simulation they never asked to watch — and on
mobile it is the difference between a page that scrolls and one that stutters.

A good "hero" embed, which runs by itself with no controls:

```
https://gaelxxl34.github.io/UTD-digital-twin/?cars=300&autoplay=1&panel=0
```

## What visitors can do

- **Play / Pause**, plus Slow, 1×, 3× and 8× speed. The spacebar toggles play.
- **Driver agents** — the slider runs to 1,000.
- **Risk takers** — what share of drivers are distracted or reckless, and so how often there is
  a crash. With 1,000 agents running, that is about 15 crashes per 10 minutes at 0 %, 74 at the
  default 5 %, 122 at 15 % and 297 at 25 %. It never reaches zero: ordinary drivers still slip
  occasionally. A crash stops both cars where they hit, with hazard lights, and traffic queues
  behind them; after a few seconds they straighten up, limp over to the shoulder and rejoin.
- **Find the blockage** points at the car holding up the longest queue, and an amber marker floats
  over the worst dozen. **Clear the jam** removes every wreck and everyone who has not moved for
  longer than a signal cycle. Following a car, **Tow it away** removes just that one.
- **Click any car** to ride along with it. A panel shows that driver's speed, where they are
  going, what they are doing right now, and a radar of every vehicle they can see. Drag while
  following to orbit the car instead; press Escape or "Stop following" to let go. On a phone the
  panel folds down to a round icon — useful if you are embedding this where screen space is tight.
- Nothing moves, and no cars appear, until Start is pressed (or `autoplay=1` is set).

## How it performs

Measured on the full road network with 1,000 agents: the simulation step costs about 2.4 ms, so
it holds 60 fps on a normal laptop with room to spare for drawing. The page shows a live `fps`
figure — if it drops below about 30 on the machines your visitors use, lower `cars`.

Cars near the camera are drawn with the full 1,120-triangle model; past 320 m they switch to a
24-triangle stand-in, which is what keeps a thousand of them affordable.

## If something goes wrong

| What you see | Cause |
|---|---|
| "Could not load: world.glb 404" | the files are not all in one folder next to `index.html` |
| "Could not load: world.glb 403" | the server is refusing `.glb`; on GitHub Pages this should not happen — check the address is right |
| Blank white box | the theme stripped the `<iframe>`; use a Custom HTML block or a shortcode plugin |
| Cars but no buildings | `world.glb` only partly uploaded — re-upload in binary mode |
| Loads but nothing moves | that is correct; press **Play** |

## Updating it later

Push the changed file to `main`; GitHub Pages republishes within a minute or two. Browsers cache aggressively, so if an
update does not appear, add a version to the URL: `?v=2`.
