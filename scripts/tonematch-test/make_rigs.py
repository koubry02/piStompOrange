#!/usr/bin/env python3
"""Writes tonematch/rigs.json: 200 players across the genres and what they play through, for tone match. The song's
artist (sent by the phone over Bluetooth) finds the player; the rig seeds the tone builder (amp and drive families,
matched to the pedal's plugins by name) and the TONE3000 search. From the players' rig rundowns, interviews and the
gear press; a family is the closest kind of amp or pedal, not the exact model. Edit the table, then run:
  python3 scripts/tonematch-test/make_rigs.py"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/tonematch/rigs.json")

# name | artists (as players' and bands' names appear on songs) | amps | drives | fx | the sound | TONE3000 words
T = """
David Gilmour|pink floyd;david gilmour|hiwatt,fender|muff,fuzz,boost|delay,plate,compressor,univibe,rotary,chorus|clean amp, fuzz or Muff for leads|Hiwatt DR103;Big Muff Ram's Head;Fender Twin
Jimi Hendrix|jimi hendrix;the jimi hendrix experience;band of gypsys|marshall|fuzz,octave|wah,univibe,room|cranked Marshall, Fuzz Face|Marshall Super Lead 1959;Fuzz Face
Stevie Ray Vaughan|stevie ray vaughan;stevie ray vaughan and double trouble;double trouble|fender|ts|spring,univibe,wah|loud Fender on the edge, Tube Screamer|Fender Vibroverb;Fender Super Reverb;Tube Screamer TS808
Eric Clapton|eric clapton;cream;derek and the dominos;blind faith|marshall,fender|boost,fuzz|wah,room,rotary|Bluesbreaker crunch, later clean Fender|Marshall Bluesbreaker JTM45;Fender Twin
Jimmy Page|led zeppelin;jimmy page;the yardbirds|marshall,supro|fuzz,boost|delay,wah,room|Supro and Marshall crunch, Tone Bender|Supro Coronado;Marshall Super Lead 1959;Tone Bender
Slash|guns n' roses;guns n roses;slash;velvet revolver;slash's snakepit|marshall|ts,boost|wah,delay,room|hot-rodded Marshall, mid-heavy|Marshall JCM800;Marshall Silver Jubilee;Marshall AFD100
Eddie Van Halen|van halen;eddie van halen|marshall,evh|boost|phaser,flanger,delay,plate|the brown sound, a slow phaser|Marshall Super Lead Plexi;EVH 5150 III;Peavey 5150
The Edge|u2;the edge|vox|boost,ts|dotted,delay,chorus,plate|chimey AC30, dotted-eighth delays|Vox AC30;Vox AC30 Top Boost
John Mayer|john mayer;john mayer trio;dead & company|fender,dumble|ts,klon|spring,delay,room|clean Fender or Dumble, light overdrive|Dumble Overdrive Special;Two Rock;Fender Super Reverb
Mark Knopfler|dire straits;mark knopfler|fender,marshall||compressor,chorus,room,delay|clean, compressed, in-between pickups|Fender Vibrolux;Soldano SLO;Marshall JTM45
Angus Young|ac/dc;acdc;ac dc|marshall|boost|room|loud Marshall, little gain|Marshall Super Lead 1959;Marshall JTM45
Malcolm Young|ac/dc;acdc|marshall||room|clean-ish Marshall rhythm, loud|Marshall Super Bass;Marshall 1959
Brian May|queen;brian may|vox|boost|delay,plate|AC30s pushed by a treble booster|Vox AC30;Rangemaster treble booster
Jack White|the white stripes;jack white;the raconteurs;the dead weather|fender,silvertone|fuzz,octave,muff|whammy,room|fuzz into a small amp, octave up|Silvertone 1485;Big Muff;Fender Twin
Tom Morello|rage against the machine;audioslave;tom morello;prophets of rage|marshall|boost|whammy,wah,delay|Marshall JCM800 crunch, Whammy|Marshall JCM800 2205
James Hetfield|metallica|mesa,marshall|ts|room|high-gain Mesa, scooped mids|Mesa Mark IIC+;Mesa Triple Rectifier
Kirk Hammett|metallica;exodus|mesa,marshall|ts|wah,delay,room|high-gain Mesa, wah on leads|Mesa Mark IIC+;Mesa Mark IV
John Frusciante|red hot chili peppers;john frusciante|marshall|ds1,muff|chorus,flanger,delay,room|Marshall Major clean to crunch|Marshall Major;Marshall Silver Jubilee;Boss DS-1
Jeff Beck|jeff beck;the jeff beck group|marshall,fender|boost|delay,room|Marshall crunch from the volume knob|Marshall JCM2000;Fender Bassman
Carlos Santana|santana;carlos santana|mesa,dumble||delay,room,wah|singing Mesa Boogie lead, long sustain|Mesa Boogie Mark I;Dumble Overdrive Special
B.B. King|b.b. king;bb king|fender,jc120||room,spring|clean, warm, a touch of hair|Fender Twin Reverb;Lab Series L5
Keith Richards|the rolling stones;rolling stones;keith richards|fender|fuzz|room|small Fender crunch, open-G Telecaster|Fender Twin;Fender Bassman;Maestro Fuzz-Tone
Kurt Cobain|nirvana;kurt cobain|fender,mesa|ds1,muff|chorus,room|DS-1 into a clean amp, chorus on verses|Mesa Studio Preamp;Fender Twin;Boss DS-1
Billy Gibbons|zz top;billy gibbons|marshall,fender|boost|room|fat humbucker crunch|Marshall Super Lead;Fender Bassman
Tony Iommi|black sabbath;tony iommi;heaven & hell|laney,marshall|boost|room|Laney with a treble booster, dark and heavy|Laney Supergroup;Rangemaster treble booster
Dimebag Darrell|pantera;damageplan|randall,mesa|metal|wah,room|solid-state high gain, scooped, tight|Randall RG100;Randall Century 200
Joe Bonamassa|joe bonamassa;black country communion|marshall,fender,dumble|ts,klon|delay,room|vintage Marshall and Dumble leads|Marshall JTM45;Dumble;Klon Centaur
Pete Townshend|the who;pete townshend|hiwatt,fender|fuzz|room|loud Hiwatt, power chords|Hiwatt DR103;Fender Bandmaster
Duane Allman|the allman brothers band;duane allman;derek and the dominos|marshall,fender||room|Marshall slide tone|Marshall 50 watt;Fender Tweed Deluxe
Albert King|albert king|fender,acoustic||room|clean and loud, big bends|Fender Twin;Acoustic 270
Freddie King|freddie king|fender,gibson||room|loud clean Fender|Fender Quad Reverb
Albert Collins|albert collins|fender||room|icy Telecaster into a Quad Reverb|Fender Quad Reverb
Buddy Guy|buddy guy|fender|fuzz|room,wah|cranked Bassman|Fender Bassman 59
Muddy Waters|muddy waters|fender||room|small Fender, slide|Fender Super;Fender Deluxe
Gary Moore|gary moore;thin lizzy|marshall|ts,boost|delay,plate|Marshall with a Guv'nor, singing leads|Marshall JTM45;Marshall Guv'nor
Peter Green|fleetwood mac;peter green|fender,orange||room|warm, out-of-phase neck pickup|Fender Bassman;Orange
Rory Gallagher|rory gallagher;taste|vox|boost|room|AC30 with a treble booster|Vox AC30;Rangemaster
Derek Trucks|tedeschi trucks band;derek trucks;the allman brothers band|fender,marshall||room|Super Reverb slide, no pedals|Fender Super Reverb;Marshall Super Lead
Warren Haynes|gov't mule;warren haynes;the allman brothers band|soldano,marshall|ts|delay,room|Soldano lead|Soldano SLO;Marshall
Gary Clark Jr.|gary clark jr.;gary clark jr|fender|fuzz|room,wah|fuzz into a Fender|Fender Vibro-King;Fuzz Face
Kenny Wayne Shepherd|kenny wayne shepherd|fender,dumble|ts|univibe,room|Texas Fender tone|Fender Twin;Dumble
Robert Cray|robert cray;the robert cray band|fender|ts|room,tremolo|clean Strat into a Fender|Fender Vibroverb
Jonny Lang|jonny lang|fender,marshall|ts|room|bluesy Strat crunch|Fender Twin;Marshall
Eric Johnson|eric johnson|fender,marshall|fuzz,ts|delay,plate,chorus|violin lead: fuzz into Marshall, clean Twin|Marshall Super Lead;Fender Twin;Fuzz Face
Jimmie Vaughan|the fabulous thunderbirds;jimmie vaughan|fender||spring|clean Fender, Strat|Fender Vibroverb
Albert Lee|albert lee|fender||spring,delay|country chicken-pickin'|Fender Twin Reverb
Brad Paisley|brad paisley|vox,dumble,fender|ts|delay,spring|Vox and Dumble clean country|Vox AC30;Dr Z;Fender Deluxe
Vince Gill|vince gill|fender,dumble||spring,delay|Telecaster through a clean Fender|Fender Deluxe;Dumble
Brent Mason|brent mason|fender||compressor,delay,spring|session country Tele|Fender Twin
Keith Urban|keith urban|vox,fender|ts|delay,chorus,plate|Vox crunch country rock|Vox AC30;Matchless
Glen Campbell|glen campbell|fender||spring,delay|clean Fender|Fender Twin
Chet Atkins|chet atkins|fender,gibson||room,tremolo|clean, warm fingerstyle|Standel;Fender Deluxe
James Burton|james burton;elvis presley|fender||spring|twangy Telecaster|Fender Twin
Danny Gatton|danny gatton|fender||spring,delay|Telecaster, tight and twangy|Fender Vibrasonic
Johnny Marr|the smiths;johnny marr;modest mouse;electronic|fender,vox|boost|chorus,tremolo,delay,plate|jangly clean, chorus and tremolo|Fender Twin;Vox AC30;Roland JC-120
Peter Buck|r.e.m.;rem|vox|boost|room,chorus|jangly Rickenbacker into a Vox|Vox AC30
Roger McGuinn|the byrds;roger mcguinn|fender||compressor,room|12-string jangle, compressed|Fender Twin
George Harrison|the beatles;george harrison|vox,fender|fuzz|rotary,room|Vox and Fender, Leslie|Vox AC30;Fender Twin
John Lennon|the beatles;john lennon|vox,fender|fuzz|room|crunchy Vox|Vox AC30
Paul McCartney|the beatles;paul mccartney;wings|vox|fuzz|room|Vox lead and rhythm|Vox AC30
Jonny Greenwood|radiohead;jonny greenwood|fender,vox|rat,ds1|delay,tremolo,plate|Fender clean to Rat|Fender Deluxe;Vox AC30;ProCo Rat
Ed O'Brien|radiohead;ed o'brien|vox,fender|ts|delay,plate,chorus|ambient delays and reverbs|Vox AC30
Thom Yorke|radiohead;thom yorke|fender,vox|rat|delay,plate|Fender with a Rat|Fender Deluxe
Noel Gallagher|oasis;noel gallagher;noel gallagher's high flying birds|marshall,vox|ts,boost|delay,room|Marshall crunch, layered|Marshall JCM800;Vox AC30
Graham Coxon|blur;graham coxon|marshall,vox|ds1,rat,fuzz|delay,room|Telecaster, Rat and Marshall|Marshall JCM800;Vox AC30
Alex Turner|arctic monkeys;alex turner;the last shadow puppets|vox,orange|fuzz|room,tremolo|Vox crunch, fuzz|Vox AC30;Orange Rockerverb
Jack Antonoff|bleachers;fun.|fender|fuzz|delay,chorus|pop guitar, fuzz|Fender Deluxe
Dan Auerbach|the black keys;dan auerbach|fender,marshall|fuzz,muff|room,tremolo|fuzzy garage blues|Fender Super;Marshall JTM45;Big Muff
Josh Homme|queens of the stone age;kyuss;eagles of death metal;them crooked vultures|ampeg,orange|fuzz,octave|room|thick, mid-heavy fuzz|Ampeg VT-22;Orange;Fuzz
Matt Bellamy|muse;matt bellamy|marshall,diezel|fuzz,octave|whammy,delay,phaser|fuzz and octaves, big|Marshall JCM800;Diezel VH4;Fuzz Factory
Dave Grohl|foo fighters;nirvana|mesa,vox|ts|room|Mesa crunch, Vox|Mesa Dual Rectifier;Vox AC30
Billie Joe Armstrong|green day;billie joe armstrong|marshall|boost|room|hot-rodded Marshall punk|Marshall Plexi Super Lead;Marshall JCM800
Tom DeLonge|blink-182;angels & airwaves;tom delonge|marshall,mesa|ts|delay,chorus|Marshall and Mesa pop punk|Marshall JCM800;Mesa Triple Rectifier
Johnny Ramone|ramones;johnny ramone|marshall||room|downstroke barre chords, Marshall|Marshall Super Lead
Steve Jones|sex pistols;steve jones|fender||room|Fender Twin cranked punk|Fender Twin
Mick Jones|the clash;big audio dynamite;mick jones|mesa,marshall||room,delay|Mesa Boogie punk|Mesa Boogie;Marshall
Joe Strummer|the clash;joe strummer|fender,vox||room|Telecaster, Vox|Vox AC30;Fender Twin
Kevin Shields|my bloody valentine;kevin shields|vox,marshall|fuzz,muff|tremolo,plate,delay|glide, walls of fuzz|Vox AC30;Big Muff
J Mascis|dinosaur jr.;dinosaur jr;j mascis|marshall,fender|muff|room|Big Muff into Marshall stacks|Marshall Super Lead;Big Muff
Thurston Moore|sonic youth;thurston moore|fender,mesa|fuzz,ds1|room,delay|noisy, alternate tunings|Fender Twin;Mesa
Billy Corgan|the smashing pumpkins;billy corgan|marshall,mesa|muff|delay,room,chorus|wall of Big Muff|Marshall JCM800;Mesa;Big Muff
Jerry Cantrell|alice in chains;jerry cantrell|bogner,marshall|ts|wah,room|Bogner crunch, sludgy|Bogner Fish;Marshall JCM800
Kim Thayil|soundgarden;kim thayil|mesa,marshall|ts|room|heavy, alternate tunings|Mesa;Marshall
Mike McCready|pearl jam;mike mccready|fender,marshall|ts,fuzz|univibe,wah,room|SRV-style leads in grunge|Fender Bassman;Marshall
Stone Gossard|pearl jam;stone gossard|marshall,fender|ts|room|crunchy rhythm|Marshall;Fender
Chris Cornell|soundgarden;audioslave;chris cornell|mesa,marshall|ts|room|heavy, open tunings|Mesa
Adam Jones|tool;adam jones|marshall,diezel|muff,fuzz|delay,flanger|Marshall Silver Jubilee, Muff|Marshall Silver Jubilee;Diezel VH4
Mike Einziger|incubus;mike einziger|vox,mesa|fuzz|delay,phaser,whammy|textured alt rock|Vox AC30;Mesa
Nick Valensi|the strokes;nick valensi|fender|ts|room|Hot Rod DeVille crunch|Fender Hot Rod DeVille
Albert Hammond Jr.|the strokes;albert hammond jr.|fender|ts|room|bright Strat crunch|Fender Hot Rod DeVille
St. Vincent|st. vincent;annie clark|orange,fender|fuzz,octave|delay,whammy|fuzzy, synth-like|Orange;Fuzz Factory
Mac DeMarco|mac demarco|fender||chorus,room|wobbly clean, chorus|Fender Twin
Kurt Vile|kurt vile;the war on drugs|fender|ts|delay,plate|hazy clean|Fender Deluxe
Adam Granduciel|the war on drugs;adam granduciel|fender,vox|ts|delay,plate,chorus|shimmering, layered delays|Fender Deluxe;Vox
Tame Impala|tame impala;kevin parker|fender,vox|fuzz|phaser,delay,chorus|phased psych fuzz|Vox AC30;Fender
Nile Rodgers|chic;nile rodgers|fender,jc120||compressor,room|clean funk chops|Fender Twin;Roland JC-120
Prince|prince;prince and the revolution|mesa,fender|ts,ds1|chorus,delay,wah|Boogie lead, funky clean|Mesa Boogie Mark I;Boss DS-1
Cory Wong|vulfpeck;cory wong|fender,jc120||compressor,room|clean, compressed funk|Fender Deluxe;Roland JC-120
Jimmy Nolen|james brown|fender||room|chicken-scratch clean|Fender Twin
Eddie Hazel|funkadelic;parliament|marshall|fuzz|wah,room|fuzzed, wah, Maggot Brain|Marshall;Fuzz Face
Steve Cropper|booker t. & the m.g.'s;booker t & the mgs;the blues brothers|fender||room|clean Telecaster soul|Fender Harvard
Curtis Mayfield|curtis mayfield;the impressions|fender||room,tremolo|clean soul|Fender Twin
Ernie Isley|the isley brothers;ernie isley|marshall,fender|fuzz|univibe,wah|fuzzy, Hendrix-like|Marshall;Fuzz Face
Wes Montgomery|wes montgomery|fender,polytone||room|warm, thumb, dark|Fender Standard;Polytone
Joe Pass|joe pass|polytone||room|warm clean jazz|Polytone Mini-Brute
George Benson|george benson|fender,polytone||room|smooth jazz clean|Fender Twin;Polytone
Pat Metheny|pat metheny;pat metheny group|jc120,acoustic||chorus,delay,plate|lush chorus and delays|Acoustic 134;Roland JC-120
John Scofield|john scofield|vox,mesa|ts|chorus,delay|jazzy grit|Vox AC30;Mesa
Bill Frisell|bill frisell|fender,vox|fuzz|delay,tremolo,plate|ambient Americana|Fender Deluxe;Vox
Kurt Rosenwinkel|kurt rosenwinkel|fender,jc120||delay,plate|clean jazz with delay|Fender Twin
Allan Holdsworth|allan holdsworth|marshall,mesa|boost|delay,chorus,plate|liquid legato lead|Marshall;Mesa
John McLaughlin|mahavishnu orchestra;john mclaughlin|marshall,mesa|boost|delay|fiery fusion|Marshall;Mesa
Al Di Meola|al di meola;return to forever|marshall,mesa|ts|delay,plate|fusion lead|Marshall;Mesa
Larry Carlton|larry carlton;steely dan|dumble,fender|ts|delay,room|ES-335 into a Dumble|Dumble Overdrive Special
Lee Ritenour|lee ritenour|fender,mesa||chorus,delay|smooth jazz clean|Fender Twin
Robben Ford|robben ford|dumble,fender|ts|delay,room|Dumble lead|Dumble Overdrive Special;Fender Super
Scott Henderson|scott henderson;tribal tech|marshall,fender|ts|delay,room|bluesy fusion|Marshall Plexi
Guthrie Govan|guthrie govan;the aristocrats|friedman,marshall|ts|delay,plate|liquid modern lead|Friedman BE-100;Marshall
Tosin Abasi|animals as leaders;tosin abasi|engl,mesa|ts|room,delay|tight modern high gain|ENGL;Mesa
Steve Vai|steve vai;whitesnake;david lee roth|carvin,marshall|ts|delay,wah,plate|singing high gain|Carvin Legacy;Marshall
Joe Satriani|joe satriani;chickenfoot|marshall,peavey|ts,fuzz|wah,delay,chorus|Marshall lead|Marshall JVM;Peavey JSX
Yngwie Malmsteen|yngwie malmsteen;rising force|marshall|ts,boost|delay,room|cranked Marshall, neoclassical|Marshall 1959;DOD 250
Randy Rhoads|ozzy osbourne;quiet riot;randy rhoads|marshall|boost,ts|delay,chorus,room|Marshall with an MXR boost|Marshall Super Lead;MXR Distortion+
Zakk Wylde|black label society;ozzy osbourne;zakk wylde|marshall|metal,ts|wah,chorus,room|Marshall JCM800 high gain|Marshall JCM800 2203
Dave Mustaine|megadeth;dave mustaine|marshall|ts|room|Marshall JVM thrash|Marshall JVM;Marshall JCM800
Marty Friedman|megadeth;marty friedman|engl,marshall|ts|delay|tight thrash lead|ENGL;Marshall
Kerry King|slayer|marshall|metal|room|Marshall high gain thrash|Marshall JCM800
Jeff Hanneman|slayer|marshall|metal|room|Marshall thrash|Marshall JCM800
Scott Ian|anthrax|randall,marshall|metal|room|tight thrash rhythm|Randall;Marshall
Alex Skolnick|testament|randall,mesa|ts|delay|thrash lead|Randall;Mesa
Mark Tremonti|alter bridge;creed;tremonti|mesa,prs|ts|wah,delay|modern rock high gain|Mesa Dual Rectifier;PRS
Myles Kennedy|alter bridge;myles kennedy|mesa,prs|ts|delay|modern rock|Mesa
Adam Dutkiewicz|killswitch engage|engl,mesa|ts|room|metalcore tight|ENGL Invader;Mesa
Misha Mansoor|periphery;misha mansoor|friedman,engl|ts|delay|djent tight|Friedman;Fortin
Synyster Gates|avenged sevenfold;synyster gates|bogner,mesa|ts|delay,room|modern metal lead|Bogner Uberschall;Mesa
Mick Thomson|slipknot;mick thomson|engl,mesa|metal|room|brutal tight high gain|Rivera;Mesa
Jim Root|slipknot;stone sour;jim root|orange,mesa|metal|room|Orange high gain|Orange Rockerverb;Mesa
Wes Borland|limp bizkit;wes borland|mesa,diezel|ts|delay,whammy|nu metal|Mesa Dual Rectifier;Diezel
Brian Head Welch|korn;brian welch|mesa,diezel|ts|delay,flanger|nu metal 7-string|Mesa Triple Rectifier
Munky|korn;james shaffer|mesa,diezel|ts|delay,flanger|nu metal|Mesa
Stephen Carpenter|deftones;stephen carpenter|mesa,fryette|ts|room|dark, down-tuned|Mesa;Fryette
Mikael Åkerfeldt|opeth;mikael akerfeldt|marshall,laney|ts|chorus,delay,room|prog death, clean and heavy|Marshall;Laney
John Petrucci|dream theater;john petrucci;liquid tension experiment|mesa|ts|delay,chorus,plate|Mesa Mark lead|Mesa Mark V;Mesa JP-2C
Alex Lifeson|rush;alex lifeson|marshall,hiwatt|ts|chorus,delay,plate|chorused prog rock|Marshall;Hiwatt
Steve Howe|yes;asia;steve howe|fender,vox||delay,room|clean prog|Fender Twin
Robert Fripp|king crimson;robert fripp|marshall,hiwatt|fuzz|delay|Fripp's sustained fuzz|Hiwatt;Burns Buzzaround
Steve Hackett|genesis;steve hackett|marshall,hiwatt|fuzz|delay,chorus,plate|singing Genesis leads|Marshall;Hiwatt
Andy Summers|the police;andy summers|marshall,fender|ts|chorus,delay,flanger|chorus and delay in reggae rock|Marshall;Fender
Steve Lukather|toto;steve lukather|mesa,bogner|ts|chorus,delay,plate|polished session lead|Bogner;Mesa;Soldano
Neal Schon|journey;neal schon|marshall,fender|ts|delay,chorus|melodic arena rock|Marshall;Fender
Richie Sambora|bon jovi;richie sambora|marshall|ts|delay,chorus,wah|80s arena rock|Marshall JCM800
George Lynch|dokken;lynch mob;george lynch|marshall,soldano|ts|delay,flanger|80s shred|Marshall;Soldano
Nuno Bettencourt|extreme;nuno bettencourt|randall|ts|delay,flanger|tight funky hard rock|Randall
Ritchie Blackmore|deep purple;rainbow;ritchie blackmore|marshall|boost|delay|cranked Marshall, tape echo|Marshall Major
Mick Mars|motley crue;mötley crüe|marshall|ts|delay|sleazy hard rock|Marshall
Rudolf Schenker|scorpions|marshall|ts|delay|hard rock rhythm|Marshall
Michael Schenker|ufo;michael schenker group;scorpions|marshall|ts|wah,delay|half-cocked wah lead|Marshall JMP
Mick Ronson|david bowie;mick ronson|marshall|fuzz|wah,room|Les Paul and Marshall glam|Marshall Major;Tone Bender
Joe Perry|aerosmith;joe perry|marshall,fender|fuzz|wah,delay|bluesy hard rock|Marshall;Fender
Brad Whitford|aerosmith|marshall|ts|room|hard rock rhythm|Marshall
Ace Frehley|kiss;ace frehley|marshall|ts|delay,room|Les Paul into Marshall|Marshall Super Lead
Paul Stanley|kiss;paul stanley|marshall|ts|room|rhythm crunch|Marshall
Rick Nielsen|cheap trick;rick nielsen|marshall,fender|ts|room|power pop crunch|Marshall
Tom Scholz|boston;tom scholz|marshall|boost|chorus,delay|Rockman sound, layered|Rockman;Marshall
Joe Walsh|eagles;james gang;joe walsh|fender,marshall|ts|wah,room|talk box rock|Fender;Marshall
Don Felder|eagles;don felder|fender,marshall|ts|delay,room|Hotel California leads|Fender Tweed;Marshall
Stephen Stills|crosby, stills, nash & young;buffalo springfield;stephen stills|fender||room|clean country rock|Fender Twin
Neil Young|neil young;crazy horse;crosby, stills, nash & young|fender|fuzz|room,tremolo|Old Black into a Tweed Deluxe, cranked|Fender Tweed Deluxe
Tom Petty|tom petty and the heartbreakers;tom petty|vox,fender||room|jangly Rickenbacker|Vox AC30;Fender
Mike Campbell|tom petty and the heartbreakers;mike campbell|vox,fender|ts|room|melodic jangle|Vox AC30;Fender
Bruce Springsteen|bruce springsteen;e street band|fender,marshall|ts|room|heartland rock|Fender;Marshall
Lindsey Buckingham|fleetwood mac;lindsey buckingham|fender,hiwatt||delay,room|fingerpicked clean|Hiwatt;Fender
Bonnie Raitt|bonnie raitt|fender|ts|room,compressor|slide, clean Fender|Fender Bandmaster
Sheryl Crow|sheryl crow|vox,fender||room|clean rock pop|Vox AC30
Lenny Kravitz|lenny kravitz|marshall,fender|fuzz|wah,room|retro rock fuzz|Marshall;Fender
Ben Harper|ben harper|fender|fuzz|room,wah|lap-steel grit|Fender
Jason Isbell|jason isbell;drive-by truckers|fender,vox|ts|room|Americana crunch|Fender Deluxe;Vox
Chris Stapleton|chris stapleton|fender,dumble|ts|room|warm country rock|Fender;Dumble
Marcus King|the marcus king band;marcus king|fender,marshall|ts|room|Southern soul blues|Fender;Marshall
Billy Strings|billy strings|acoustic||room|bluegrass, acoustic|acoustic
Tommy Emmanuel|tommy emmanuel|acoustic||room,compressor|fingerstyle acoustic|acoustic
Bob Marley|bob marley;the wailers;bob marley & the wailers|fender||spring|reggae skank, clean|Fender Twin
Ernest Ranglin|ernest ranglin|fender||spring|ska jazz clean|Fender
Tom Verlaine|television;tom verlaine|fender||room|clean, wiry|Fender
Robert Smith|the cure;robert smith|fender,jc120|ts|chorus,flanger,delay,plate|chorus and flanger, goth|Roland JC-120;Fender
Daniel Ash|bauhaus;love and rockets|fender,jc120|ts|flanger,delay,plate|post-punk effects|Roland JC-120
Bernard Sumner|joy division;new order;bernard sumner|vox,jc120|ts|chorus,delay|post-punk chorus|Vox;Roland JC-120
Steve Albini|big black;shellac|fender,sound city||room|metallic and harsh|Sound City
Omar Rodríguez-López|the mars volta;at the drive-in|marshall,fender|fuzz|delay,wah,whammy|chaotic prog|Marshall;Fender
Mike Stern|mike stern;miles davis|fender,jc120|ts|chorus,delay|jazz-rock chorus|Roland JC-120;Fender
Steve Morse|deep purple;dixie dregs;steve morse band|engl,marshall|ts|delay,chorus|fusion rock|ENGL
Paul Gilbert|mr. big;racer x;paul gilbert|marshall,laney|ts|delay|shred rock|Marshall;Laney
Ty Tabor|king's x;ty tabor|bogner,fender|ts|chorus,delay|chorused progressive|Bogner
Brian Setzer|stray cats;brian setzer orchestra;brian setzer|fender||slapback,room|rockabilly slapback|Fender Bassman
Scotty Moore|elvis presley;scotty moore|fender||slapback|rockabilly slapback|Ray Butts EchoSonic
Chuck Berry|chuck berry|fender||room|loud Fender, Gibson hollowbody|Fender Dual Showman
Dick Dale|dick dale;dick dale and his del-tones|fender||spring|surf: spring reverb, Showman|Fender Showman
Hank Marvin|the shadows;hank marvin|vox||delay,spring|echo-drenched instrumental|Vox AC30
Link Wray|link wray|fender|fuzz|room|raw, distorted|Fender
Ry Cooder|ry cooder|fender||room,spring|slide, warm|Fender
Lowell George|little feat;lowell george|fender|ts|compressor,room|compressed slide|Fender
Sonny Landreth|sonny landreth|fender|ts|room,delay|slide, Dumble-ish|Fender;Dumble
Jerry Garcia|grateful dead;jerry garcia band;jerry garcia|fender,mcintosh||room,delay|clean, round|Fender Twin;McIntosh
Bob Weir|grateful dead;dead & company;bob weir|fender||room|clean rhythm|Fender Twin
Trey Anastasio|phish;trey anastasio|fender|ts|delay,room|TS into a Fender Deluxe|Fender Deluxe;Tube Screamer
Mike Gordon|phish||||room|bass|bass
Peter Frampton|peter frampton;humble pie|marshall,fender|ts|wah,room|talk box, singing Les Paul|Marshall;Fender
Paul Kossoff|free;paul kossoff|marshall||room|vibrato-laden Les Paul and Marshall|Marshall Super Lead
Mick Taylor|the rolling stones;john mayall & the bluesbreakers|marshall,fender||room|lyrical blues rock|Marshall;Fender
Ronnie Wood|the rolling stones;faces;ronnie wood|fender,marshall||room|loose rock rhythm|Fender;Marshall
Stevie Salas|stevie salas|marshall|fuzz|wah|funky rock|Marshall
Vernon Reid|living colour;vernon reid|marshall,mesa|ts|whammy,delay|avant funk metal|Marshall;Mesa
Ann Wilson|heart||||room|vocals|vocals
Nancy Wilson|heart;nancy wilson|fender,marshall||room|acoustic and crunch|Fender;Marshall
Lita Ford|the runaways;lita ford|marshall|ts|delay|80s metal|Marshall
Orianthi|orianthi|mesa,marshall|ts|delay|rock blues shred|Mesa;Marshall
Nita Strauss|alice cooper;nita strauss|marshall,mesa|ts|delay|modern hard rock|Marshall;Mesa
Yvette Young|covet;yvette young|fender,jc120||delay,chorus,plate|clean tapping math rock|Fender;Roland JC-120
Polyphia|polyphia;tim henson;scott lepage|kemper,fender||delay,chorus|clean modern prog|Fender;Kemper
Mateus Asato|mateus asato|fender,suhr||delay,chorus|clean neo-soul|Fender
Tom Misch|tom misch|fender||chorus,room|clean neo-soul|Fender Hot Rod Deluxe
Ichika Nito|ichika nito|fender,jc120||delay,chorus|clean, airy|Fender
Plini|plini|fender,friedman|ts|delay,chorus,plate|airy prog|Fender;Friedman
Chon|chon||||delay|clean math rock|clean
Nick Johnston|nick johnston|fender,marshall|ts|delay|melodic instrumental|Fender;Marshall
Cory Henry||||||keys|keys
"""


def main():
    rigs = []
    seen = set()
    for line in T.strip().splitlines():
        p = line.split("|")
        if len(p) < 7:
            continue
        name, artists, amps, drives, fx, sound, t3k = p[:7]
        if not artists or not amps or name in seen:       # not a guitar rig (vocals, keys, bass), or twice
            continue
        seen.add(name)
        rigs.append({"name": name, "artists": [a.strip() for a in artists.split(";") if a.strip()],
                     "amps": [a.strip() for a in amps.split(",") if a.strip()], "drives": [d.strip() for d in drives.split(",") if d.strip()],
                     "fx": [f.strip() for f in fx.split(",") if f.strip()], "gain": sound,
                     "tone3000": [t.strip() for t in t3k.split(";") if t.strip() and t.strip() not in ("acoustic", "clean", "bass", "vocals", "keys")]})
    old = json.load(open(OUT))
    fam = old["families"]
    fam.update({
        "evh": ["dark terror", "plexi", "amplifier-x"], "engl": ["dark terror", "amplifier-x"], "diezel": ["dark terror", "amplifier-x"],
        "bogner": ["amplifier-x", "plexi"], "friedman": ["plexi", "dark terror"], "matchless": ["ac30", "supersonic"],
        "magnatone": ["supersonic"], "polytone": ["supersonic"], "acoustic": ["supersonic"], "gibson": ["supersonic", "tiny terror"],
        "ampeg": ["tiny terror", "supersonic"], "carvin": ["amplifier-x", "dark terror"], "prs": ["amplifier-x", "plexi"],
        "fryette": ["dark terror", "amplifier-x"], "kemper": ["supersonic", "amplifier-x"], "suhr": ["supersonic", "amplifier-x"],
        "mcintosh": ["supersonic"], "sound city": ["plexi", "tiny terror"], "two rock": ["supersonic"], "dr z": ["ac30"],
    })
    json.dump({"_about": old["_about"], "rigs": rigs, "families": fam}, open(OUT, "w"), indent=0, ensure_ascii=False)
    print("%d rigs in %s" % (len(rigs), os.path.normpath(OUT)))


if __name__ == "__main__":
    main()
