#!/bin/sh
# Rebuild the twin from a fresh OpenStreetMap export:  sh rebuild.sh path/to/map.osm
set -e
pip install trimesh shapely mapbox_earcut networkx numpy
python3 osm_to_layers.py "$1" .
python3 signalise.py graph.json          # put each traffic signal at the junction it controls
python3 layers_to_glb.py layers.json world_raw.glb
python3 extras.py layers.json ../site/extras.json
# NOTE: this overwrites the kerb half-widths (e[7], e[8]) that were measured off the built
# geometry and baked into site/graph.json by hand. Without them the page falls back to estimating
# the kerb from the lane count, which puts cars slightly off the painted lines on divided roads.
cp graph.json ../site/graph.json
npx -y @gltf-transform/cli@4 optimize world_raw.glb ../site/world.glb --compress meshopt --texture-compress false --simplify false --instance false --flatten false --join false
