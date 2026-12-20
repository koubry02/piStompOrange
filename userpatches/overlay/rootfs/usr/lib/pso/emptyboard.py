"""The Empty preset: In 1 straight to Out 1 and 2, no effects, to build a preset from scratch.

It is always there: the image makes it and the agent writes it again whenever it is missing or something was
saved over it. The agent never saves over it (Save from it makes a new preset), never replaces it with an
imported one, and the footswitches step past it.
"""
import os
import shutil

NAME = "Empty.pedalboard"
TITLE = "Empty"

MANIFEST = """@prefix ingen: <http://drobilla.net/ns/ingen#> .
@prefix lv2:   <http://lv2plug.in/ns/lv2core#> .
@prefix pedal: <http://moddevices.com/ns/modpedal#> .
@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .

<Empty.ttl>
    lv2:prototype ingen:GraphPrototype ;
    a lv2:Plugin ,
        ingen:Graph ,
        pedal:Pedalboard ;
    rdfs:seeAlso <Empty.ttl> .
"""

BOARD = """@prefix atom:  <http://lv2plug.in/ns/ext/atom#> .
@prefix doap:  <http://usefulinc.com/ns/doap#> .
@prefix ingen: <http://drobilla.net/ns/ingen#> .
@prefix lv2:   <http://lv2plug.in/ns/lv2core#> .
@prefix midi:  <http://lv2plug.in/ns/ext/midi#> .
@prefix mod:   <http://moddevices.com/ns/mod#> .
@prefix pedal: <http://moddevices.com/ns/modpedal#> .
@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .

_:b1
    ingen:tail <capture_1> ;
    ingen:head <playback_1> .

_:b2
    ingen:tail <capture_1> ;
    ingen:head <playback_2> .

<capture_1>
    a lv2:AudioPort ,
        lv2:InputPort ;
    lv2:index 0 ;
    lv2:name "Capture 1" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "capture_1" .

<capture_2>
    a lv2:AudioPort ,
        lv2:InputPort ;
    lv2:index 1 ;
    lv2:name "Capture 2" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "capture_2" .

<playback_1>
    a lv2:AudioPort ,
        lv2:OutputPort ;
    lv2:index 2 ;
    lv2:name "Playback 1" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "playback_1" .

<playback_2>
    a lv2:AudioPort ,
        lv2:OutputPort ;
    lv2:index 3 ;
    lv2:name "Playback 2" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "playback_2" .

<>
    doap:name "Empty" ;
    pedal:unitName "" ;
    pedal:unitModel "" ;
    pedal:width 3000 ;
    pedal:height 2000 ;
    pedal:addressings <addressings.json> ;
    pedal:version 0 ;
    ingen:polyphony 1 ;
    ingen:arc _:b1 ,
        _:b2 ;
    ingen:port <capture_1> ,
        <capture_2> ,
        <playback_1> ,
        <playback_2> ;
    lv2:port <capture_1> ,
        <capture_2> ,
        <playback_1> ,
        <playback_2> ;
    a lv2:Plugin ,
        ingen:Graph ,
        pedal:Pedalboard .
"""


DEFAULT = "default.pedalboard"


def write_default(pedalboards):
    """mod-ui's own fallback (it loads default.pedalboard when a preset can't be read, and copies one in when it is
    missing): In 1 straight to Out 1 and 2, like Empty, in place of pi-Stomp's board. The app never lists it."""
    bundle = os.path.join(pedalboards, DEFAULT)
    if os.path.lexists(bundle):
        shutil.rmtree(bundle, ignore_errors=True)
    os.makedirs(bundle)
    for name, body in (("manifest.ttl", MANIFEST.replace("Empty.ttl", "default.ttl")), ("default.ttl", BOARD),
                       ("addressings.json", "{}\n")):
        with open(os.path.join(bundle, name), "w", encoding="utf-8") as f:
            f.write(body)


def path_in(pedalboards):
    return os.path.join(pedalboards, NAME)


def is_clean(bundle):
    """True when the bundle still is the Empty preset: nothing saved over it (no effect, same name)."""
    try:
        with open(os.path.join(bundle, "Empty.ttl"), encoding="utf-8") as f:
            s = f.read()
    except OSError:
        return False
    return "ingen:block" not in s and 'doap:name "Empty"' in s and os.path.isfile(os.path.join(bundle, "manifest.ttl"))


def ensure(pedalboards, owner=None):
    """Writes the Empty preset when it is missing or was changed; True when it wrote it."""
    bundle = path_in(pedalboards)
    if is_clean(bundle):
        return False
    tmp = bundle + ".new"
    if os.path.lexists(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for name, body in (("manifest.ttl", MANIFEST), ("Empty.ttl", BOARD), ("addressings.json", "{}\n")):
        with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
            f.write(body)
    if os.path.lexists(bundle):
        shutil.rmtree(bundle, ignore_errors=True)
    os.rename(tmp, bundle)
    if owner:
        for root, dirs, files in os.walk(bundle):
            for n in [root] + [os.path.join(root, x) for x in dirs + files]:
                try:
                    shutil.chown(n, owner, owner)
                except (OSError, LookupError):
                    pass
    return True
