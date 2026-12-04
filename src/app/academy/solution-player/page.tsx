import { SolutionPlayer } from "@/modules/academy/solution-player/SolutionPlayer";
import { playableProblems } from "@/modules/academy/playable";
import { MathJaxScripts } from "../MathJaxScripts";

export const metadata = { title: "Solution Player" };

export default function SolutionPlayerPage() {
  return (
    <>
      <MathJaxScripts />
      <SolutionPlayer problems={playableProblems()} />
    </>
  );
}
