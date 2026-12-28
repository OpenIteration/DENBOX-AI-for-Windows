// Everything a person can begin with, in the order in which it is shown. Nothing is made before its make() is called.
import { starts } from './starts.mjs';
import { start_garden } from './start_garden.mjs';
import { start_house } from './start_house.mjs';
import { start_room } from './start_room.mjs';
import { start_terrain } from './start_terrain.mjs';
import { start_stage } from './start_stage.mjs';
import { start_gears } from './start_gears.mjs';
import { start_clock } from './start_clock.mjs';
import { start_camera } from './start_camera.mjs';
import { start_bridge } from './start_bridge.mjs';
import { start_molecule } from './start_molecule.mjs';

const NAMES = { lamp: 'Desk lamp', invitation: 'Invitation', budget: 'Budget', mirror: 'Mirror', vase: 'Vase', puzzle: 'Puzzle cube', garden: 'Point garden', orrery: 'Planets', popup: 'Pop-up book', house: 'Paper house', room: 'Living room', terrain: 'Mountain map', stage: 'Product stage', gears: 'Gears', clock: 'Clock', camera: 'Camera', bridge: 'Bridge', molecule: 'Molecule' };
/** [{id, name, about, make}]: the lamp, the other scenes of starts.mjs, then paper and rooms, then things that move. make() gives a new, checked scene. */
export const shelf = [...starts.filter((s) => s.id === 'lamp'), ...starts.filter((s) => s.id !== 'lamp'), start_garden, start_house, start_room, start_terrain, start_stage, start_gears, start_clock, start_camera, start_bridge, start_molecule].map((s) => ({ id: s.id, name: NAMES[s.id] || s.name, about: s.about, make: s.make }));
