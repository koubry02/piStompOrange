#!/usr/bin/env python3
"""Reads every *.lv2 bundle in a folder (the plugin bundle the image installs, untarred, plus
userpatches/overlay/rootfs/usr/lib/pso/routing) and writes each plugin's ports, ranges, choices and versions as JSON.
Needs rdflib. make_presets.py reads the plugins it uses from that (trimmed to them: plugins.json).
Run: python3 scripts/presets/lv2db.py <folder> <out.json>"""
import sys, os, json, glob, rdflib
from rdflib.namespace import RDF, RDFS
LV2 = rdflib.Namespace("http://lv2plug.in/ns/lv2core#")
DOAP = rdflib.Namespace("http://usefulinc.com/ns/doap#")
root = sys.argv[1]; out = {}
for b in sorted(glob.glob(os.path.join(root, '*.lv2'))):
    g = rdflib.Graph()
    for t in glob.glob(os.path.join(b, '*.ttl')):
        try: g.parse(t, format='turtle', publicID='file://' + os.path.abspath(t))
        except Exception as e: pass
    for p in g.subjects(RDF.type, LV2.Plugin):
        ports = []
        for port in g.objects(p, LV2.port):
            types = set(str(x).split('#')[-1] for x in g.objects(port, RDF.type))
            def v(pred):
                x = g.value(port, pred); return None if x is None else x.toPython()
            props = [str(x).split('#')[-1] for x in g.objects(port, LV2.portProperty)]
            sp = [{'label': str(g.value(s, RDFS.label)), 'value': g.value(s, RDF.value).toPython()} for s in g.objects(port, LV2.scalePoint) if g.value(s, RDF.value) is not None]
            ports.append({'index': v(LV2['index']), 'symbol': v(LV2.symbol), 'name': v(LV2.name), 'types': sorted(types),
                          'min': v(LV2.minimum), 'max': v(LV2.maximum), 'default': v(LV2.default), 'props': props, 'points': sp})
        ports.sort(key=lambda x: (x['index'] if isinstance(x['index'], int) else 999))
        name = g.value(p, DOAP.name)
        mi = g.value(p, LV2.minorVersion); mc = g.value(p, LV2.microVersion)
        PATCH = rdflib.Namespace("http://lv2plug.in/ns/ext/patch#"); MOD = rdflib.Namespace("http://moddevices.com/ns/mod#")
        params = [{'uri': str(w), 'types': [str(t) for t in g.objects(w, MOD.fileTypes)]} for w in g.objects(p, PATCH.writable)]
        out[str(p)] = {'bundle': os.path.basename(b), 'name': str(name) if name else '', 'ports': ports,
                       'minor': mi.toPython() if mi is not None else 0, 'micro': mc.toPython() if mc is not None else 0,
                       'params': params}
json.dump(out, open(sys.argv[2], "w"), indent=0, default=float)
print(len(out))
