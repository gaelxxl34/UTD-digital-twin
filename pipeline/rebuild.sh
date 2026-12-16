#!/bin/sh
# Rebuild the twin from a fresh OpenStreetMap export:  sh rebuild.sh path/to/map.osm
set -e
pip install trimesh shapely mapbox_earcut networkx numpy
python3 osm_to_layers.py "$1" .
python3 layers_to_glb.py layers.json world_raw.glb
python3 extras.py layers.json ../site/extras.json
cp graph.json ../site/graph.json
npx -y @gltf-transform/cli@4 optimize world_raw.glb ../site/world.glb --compress meshopt --texture-compress false --simplify false --instance false --flatten false --join false
