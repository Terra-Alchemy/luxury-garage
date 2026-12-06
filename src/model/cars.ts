import {LIFT_TOP_RAISED, LIFT_UNDER, ftIn} from './layout.ts';

// The collection: five Porsches, each a detailed model downloaded from Sketchfab (CC BY 4.0) and
// turned into clay by blender/prep_car.py (list in assets/cars.json), loaded from public/cars.
// One per bay on the floor under the lift, and bay 4 stacks the two early 911s. L, W and H are the
// real car's length, width (without mirrors) and height, used for the notes, the plan and the
// clearance strings before the model has loaded. Nose points to -z.

export type Level = 'upper' | 'lower';
export type CarSpec = {
  id: string; name: string; make: string; model: string;
  L: number; W: number; H: number;
  bay: number; level: Level;
  note: string;
  file: string; author: string; license: string; url: string;
};

/** Roof height of a car on the raised lift, and the gap over a car parked under it. */
const onLift = (h: number) => ftIn(LIFT_TOP_RAISED + h);
const under = (h: number) => ftIn(LIFT_UNDER - h);

const CC = 'CC BY 4.0';

export const CARS: CarSpec[] = [
  {
    id: 'gt3-992', name: 'Porsche 911 GT3 (992)', make: 'Porsche', model: '911 GT3 (992)',
    L: 4.573, W: 1.852, H: 1.279, bay: 1, level: 'lower',
    note: `The newest car; even with its swan-neck wing there is ${under(1.279)} under the runways.`,
    file: 'cars/gt3-992.glb', author: 'sohyalebret', license: CC,
    url: 'https://sketchfab.com/3d-models/porsche-911-gt3-2022-39df8be273464c6980171f5758bfde97',
  },
  {
    id: '911-singer', name: 'Porsche 911 Reimagined by Singer', make: 'Porsche', model: '911 Reimagined by Singer',
    L: 4.25, W: 1.775, H: 1.29, bay: 2, level: 'lower',
    note: `A 964 reimagined by Singer; ${under(1.29)} between its roof and the lift above.`,
    file: 'cars/911-singer.glb', author: 'weecheehong', license: CC,
    url: 'https://sketchfab.com/3d-models/porsche-911-singer-30a53572d4384db88831b5198fe470d1',
  },
  {
    id: '930-turbo', name: 'Porsche 911 Turbo (930, 1975)', make: 'Porsche', model: '911 Turbo (930, 1975)',
    L: 4.291, W: 1.775, H: 1.32, bay: 3, level: 'lower',
    note: `The first 911 Turbo, whale tail and all; ${under(1.32)} to spare under the lift.`,
    file: 'cars/930-turbo.glb', author: 'lionsharp', license: CC,
    url: 'https://sketchfab.com/3d-models/free-1975-porsche-911-930-turbo-8568d9d14a994b9cae59499f0dbed21e',
  },
  {
    id: '911-1964', name: 'Porsche 911 (1964)', make: 'Porsche', model: '911 (1964)',
    L: 4.163, W: 1.61, H: 1.32, bay: 4, level: 'upper',
    note: `The first-year 911 rides the lift, roof ${onLift(1.32)} above the floor.`,
    file: 'cars/911-1964.glb', author: 'tonielpro520', license: CC,
    url: 'https://sketchfab.com/3d-models/1964-porsche-911-ab60b9e064e645ab96aeabe7772e4d49',
  },
  {
    id: '911-classic', name: 'Porsche 911 (classic)', make: 'Porsche', model: '911 (classic)',
    L: 4.163, W: 1.61, H: 1.32, bay: 4, level: 'lower',
    note: `Parks under the 1964 car: ${under(1.32)} between its roof and the runways.`,
    file: 'cars/911-classic.glb', author: 'PapaX007', license: CC,
    url: 'https://sketchfab.com/3d-models/porsche-911-5eb2c59dd6f24b56af57d3e9fc29bf14',
  },
];

export const carById = (id: string) => CARS.find(c => c.id === id)!;
