// His small sounds, for a page that has them switched on. All of them lie in one file (denbo-sounds.m4a); this file knows where. It makes no sound by itself:
// the page gives the bytes and an AudioContext, and passes on what createDenbo tells it with onAct and onEvent.
// Each sound has three versions: [start, length, the second inside it that belongs to the movement].
const SLICES = {tick:[[0.1,0.1,0.0], [0.26,0.1,0.0], [0.42,0.1,0.0]], hover:[[0.58,2.0,0.0], [2.64,2.0,0.0], [4.7,2.0,0.0]], fin1:[[6.76,0.24,0.004], [7.06,0.24,0.004], [7.36,0.24,0.004]], fin2:[[7.66,0.24,0.004], [7.96,0.24,0.004], [8.26,0.24,0.004]], fin3:[[8.56,0.24,0.004], [8.86,0.24,0.004], [9.16,0.24,0.004]], oh:[[9.46,0.34,0.0], [9.86,0.3604,0.0], [10.2804,0.323,0.0]], curious:[[10.6634,0.3,0.0], [11.0234,0.318,0.0], [11.4014,0.285,0.0]], boop:[[11.7464,0.16,0.0], [11.9664,0.16,0.0], [12.1864,0.16,0.0]], hop:[[12.4064,0.36,0.0], [12.8264,0.3816,0.0], [13.268,0.342,0.0]], land:[[13.67,0.2,0.0], [13.93,0.2,0.0], [14.19,0.2,0.0]], whistle:[[14.45,0.6,0.0], [15.11,0.6,0.0], [15.77,0.6,0.0]], giggle:[[16.43,0.64,0.0], [17.13,0.6784,0.0], [17.8684,0.608,0.0]], hmpf:[[18.5364,0.38,0.012], [18.9764,0.398,0.012], [19.4344,0.365,0.012]], shy:[[19.8594,0.35,0.0], [20.2694,0.371,0.0], [20.7004,0.3325,0.0]], yawn:[[21.0928,1.5,0.65], [22.6528,1.584,0.689], [24.2968,1.43,0.6175]], dizzy:[[25.7868,1.23,0.0], [27.0768,1.302,0.0], [28.4388,1.17,0.0]], proud:[[29.6688,0.84,0.27], [30.5688,0.8904,0.2862], [31.5192,0.798,0.2565]], sneeze:[[32.3772,0.46,0.23], [32.8972,0.4738,0.2438], [33.431,0.4485,0.2185]], knock:[[33.9395,0.42,0.0], [34.4195,0.42,0.0], [34.8995,0.42,0.0]], purr:[[35.3795,1.0,0.0], [36.4395,1.0,0.0], [37.4995,1.0,0.0]]};
// Which sound belongs to an act, and at which second of it.
const ACTS = {'boop':[['boop',0]], 'purr':[['purr',0]], 'knock':[['knock',0]], 'hop':[['hop',0.11],['land',0.59]], 'missed':[['hop',0.14],['land',0.42],['whistle',2.75]], 'giggle':[['giggle',0.13]], 'offended':[['hmpf',2.5]], 'crush':[['oh',0],['shy',2.65]], 'stretch':[['yawn',1.5]], 'dizzy':[['dizzy',0],['tick',2.72]], 'proud':[['proud',0.4]], 'sneeze':[['sneeze',0.8]], 'unfold':[['fin1',1.296],['fin2',1.35],['fin3',1.584]], 'lift':[['hover',0]], 'drop':[['land',0]], 'offendedQuick':[['hmpf',1.15]], 'jump':[['hop',0.13],['land',0.77]], 'flip':[['hop',0.13],['land',0.83]], 'curious':[['curious',0]]};
export async function createSounds(context, bytes, volume = 0.5) {
  const all = await context.decodeAudioData(bytes), out = context.createGain(), last = {}, when = {}; let hum = null; out.gain.value = volume; out.connect(context.destination);
  function one(name, at) {
    const list = SLICES[name]; let n = Math.floor(Math.random() * list.length); if (n === last[name]) n = (n + 1) % list.length; last[name] = n;
    const [start, length, moment] = list[n], s = context.createBufferSource(), g = context.createGain(), t = Math.max(context.currentTime, at - moment); s.buffer = all; s.connect(g); g.connect(out);
    if (name === 'hover') { s.loop = true; s.loopStart = start; s.loopEnd = start + length; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(1, t + 0.15); s.start(t, start); } else s.start(t, start, length);
    return { s, g };
  }
  const still = () => { if (hum) { const t = context.currentTime; hum.g.gain.setTargetAtTime(0, t, 0.05); hum.s.stop(t + 0.3); hum = null; } };
  return {
    /** act: what onAct or onEvent said; the same word from both sounds once. speed: how much faster than written he plays the act this time. */
    play(act, speed = 1) { if (context.currentTime - (when[act] ?? -1) < 0.1) return; when[act] = context.currentTime; for (const [name, at] of ACTS[act] ?? []) if (name !== 'hover') one(name, context.currentTime + at / speed); if (act === 'lift' && !hum) hum = one('hover', context.currentTime); if (act === 'drop') still(); },
    loud(v) { out.gain.value = v; }, quiet: still,
  };
}
