import { notFound } from "next/navigation";
import { SolutionPlayer } from "@/modules/academy/solution-player/SolutionPlayer";
import { playableProblem, playableProblems } from "@/modules/academy/playable";
import { MathJaxScripts } from "../../MathJaxScripts";

export const metadata = { title: "Solution Player" };

export default async function SolutionPlayerProblem({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const one = playableProblem(decodeURIComponent(id));
  if (!one) notFound();
  return (
    <>
      <MathJaxScripts />
      <SolutionPlayer problems={playableProblems()} initialId={one.id} />
    </>
  );
}
