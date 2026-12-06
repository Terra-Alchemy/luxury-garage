// Dimensions of the garage, in metres (drawn in feet-inches). Frame: +x east along the door wall,
// +y up, +z out through the garage doors (the doors are the "front"); the back storage wall is at
// z = -D. The floor is y = 0 and the interior runs x in [X_W, X_E], z in [-D, 0]: the four car
// bays are centred on x = 0, and a fifth bay at the west end, beside the house entry, is a lounge.

export const FT = 0.3048;
export const IN = 0.0254;

export const D = 34 * FT;          // 34'-0" clear inside
export const H = 15 * FT;          // 15'-0" clear ceiling: two cars stacked on a lift, with room
export const WALL = 0.3;
export const ROOF = 0.45;
export const PARAPET = 0.75;
export const GRADE = -0.1;         // site grade, 4" below the slab

export const BAY_W = 12.5 * FT;    // 12'-6" bay, 5 bays = 62'-6"
export const BAYS = [-1.5, -0.5, 0.5, 1.5].map(i => i * BAY_W); // the four car bays, each with a lift
export const LOUNGE_X = BAYS[0] - BAY_W;                         // the fifth bay: lounge, no lift
export const DOORS = [LOUNGE_X, ...BAYS];                        // a glass door on every bay
export const X_E = 28 * FT;                    // east wall, inside face
export const X_W = -28 * FT - BAY_W;           // west wall, inside face
export const W = X_E - X_W;                    // 68'-6" clear inside
export const X_MID = (X_E + X_W) / 2;
export const DOOR_W = 10 * FT;     // 10'-0" x 9'-0" full-view glass sectional doors
export const DOOR_H = 9 * FT;
export const DOOR_PANELS = 4;
export const TRACK = {vertical: 3.95, radius: 0.3, z: -0.06}; // high-lift track: vertical to 12'-11"

// Four-post storage lift, one per bay: Rotary Direct Lift Pro Park 9 Plus (PP9P), 9,000 lb, from
// the 2025 cut sheet. 109 1/2" clear between columns, 10'-1 1/2" over the columns, 16'-1 1/8" long
// without ramps, columns 8'-1" tall, 20" runways 39" apart, 4 3/4" runway height, 84" maximum rise
// to the runway top, 79 1/4" clear under the runways, 37" approach ramps. Centred on CAR_Z.
export const CAR_Z = -4.2;          // car centre on the lift, and parked under it
const POST = 6 * IN;                // column: (121 1/2" - 109 1/2") / 2
const POST_CC = 193.125 * IN - POST; // column centres, front to rear
const BEAM_D = 0.2;                 // cross-beam depth (z), round the columns
export const LIFT = {
  postX: (109.5 * IN) / 2 + POST / 2,
  zF: CAR_Z + POST_CC / 2,
  zR: CAR_Z - POST_CC / 2,
  post: POST,
  postH: 97 * IN,                   // 8'-1"
  beamD: BEAM_D,
  runC: (39 * IN + 20 * IN) / 2,    // runway centre from the bay centre (car track)
  runW: 20 * IN,
  runT: 4.75 * IN,                  // runway depth: it sits on the floor when lowered
  runZ0: CAR_Z + POST_CC / 2 - BEAM_D / 2, // runway front (door) end, at the front beam
  runZ1: CAR_Z - POST_CC / 2 + BEAM_D / 2, // runway rear end
  rampZ: CAR_Z + POST_CC / 2 + BEAM_D / 2, // approach ramp hinge, at the front face of the front beam
  low: 4.75 * IN,                   // runway top, lowered
  rise: 79.25 * IN,                 // travel = clear under the runways, raised
  rampL: 37 * IN,
};
export const LIFT_TOP_RAISED = LIFT.low + LIFT.rise; // 84" maximum rise
export const LIFT_UNDER = LIFT_TOP_RAISED - LIFT.runT; // runway underside, raised: 79 1/4"

// Casework and fit-out
export const CASE_D = 0.61;         // tall cabinets 24" deep
export const COUNTER_H = 0.914;     // 36" counter
export const CLERESTORY = {y0: 3.35, y1: 4.32};
export const SKY_BAY = {w: 1.22, d: 2.44, z: -4.2};            // 4'x8' skylight over each bay
export const SKY_LINEAR = {x0: -7.6, x1: 7.6, z0: -D, z1: -D + 0.8}; // wall-washing slot over storage

// House entry (west wall): door up a three-riser stair, house floor 18" above the garage.
export const ENTRY = {z: -8.55, w: 0.914, h: 2.44, rise: 0.457, landing: 1.2};

// Lounge in the fifth bay: the Wells sectional with its back to the west wall, between the house
// entry's drop zone and the doors, facing the cars; rug and coffee table in front. Positions of the
// set's origin (sectional back, centre of its length) and footprints in the set's own frame
// (x out from the wall, z along it), from public/furniture/wells-lounge.json.
export const LOUNGE = {
  x: X_W + 0.04, z: -3.4,
  sofa: {x0: 0, x1: 0.88, z0: -1.4, z1: 1.4, h: 0.72}, chaise: {x1: 1.55, w: 0.94}, // 110" x 34 1/2", chaise 37" x 61"
  table: {x0: 1.28, x1: 2.2, z0: -0.86, z1: 0.05, h: 0.68}, rug: {x0: 1.04, x1: 2.81, z0: -1.29, z1: 0.88},
};

// Cars parked outside wait on the apron, in line with their bay.
export const APRON_Z = [5.6, 11.6];

export const ftIn = (m: number) => {
  const sign = m < 0 ? '-' : '';
  const total = Math.round(Math.abs(m) / IN);
  return `${sign}${Math.floor(total / 12)}'-${total % 12}"`;
};
