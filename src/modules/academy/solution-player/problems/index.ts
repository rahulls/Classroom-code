// The problems, in the order they appear in the dropdown.
// To add a problem: copy _template.ts, fill it in, import it here and add it to the list.
import type { Problem } from "../types";
import { problem as mathsHeights } from "./maths-heights-and-distances";
import { problem as physicsProjectile } from "./physics-projectile-motion";
import { problem as chemistryMole } from "./chemistry-mole-concept";
import { problem as mathsApSum } from "./maths-ap-sum";

export const PROBLEMS: Problem[] = [mathsHeights, physicsProjectile, chemistryMole, mathsApSum];

/** The problem at position i in the dropdown; falls back to the first one. */
export function problemAt(i: number): Problem {
  return PROBLEMS[i] ?? mathsHeights;
}
