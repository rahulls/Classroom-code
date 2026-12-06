import { VOICES as EDU_VOICES } from "../edu/voices";

// Curious Facts narrators (Kokoro, on this PC). Rahul wants an American-Indian / American-Asian
// accent, not a purely Indian one: Kokoro's Indian voices mixed 60/40 with an American voice and read
// with American English pronunciation. The engine wrapper (curious_video.py) turns a
// "name*weight+name*weight" id into the blended voice.

export type CuriousVoice = { id: string; name: string; gender: "female" | "male"; accent: string };

export const VOICES: CuriousVoice[] = [
  { id: "hf_alpha*0.6+af_heart*0.4", name: "Alpha", gender: "female", accent: "American-Indian" },
  { id: "hf_beta*0.6+af_bella*0.4", name: "Beta", gender: "female", accent: "American-Indian" },
  { id: "hm_omega*0.6+am_michael*0.4", name: "Omega", gender: "male", accent: "American-Indian" },
  { id: "hm_psi*0.6+am_fenrir*0.4", name: "Psi", gender: "male", accent: "American-Indian" },
  { id: "hf_alpha", name: "Alpha (stronger)", gender: "female", accent: "Indian" },
  { id: "hf_beta", name: "Beta (stronger)", gender: "female", accent: "Indian" },
  { id: "hm_omega", name: "Omega (stronger)", gender: "male", accent: "Indian" },
  { id: "hm_psi", name: "Psi (stronger)", gender: "male", accent: "Indian" },
  ...EDU_VOICES,
];

export const DEFAULT_VOICES = VOICES.filter((v) => v.accent === "American-Indian").map((v) => v.id);

export const voiceLabel = (id: string | undefined) => {
  const v = VOICES.find((x) => x.id === id);
  return v ? `${v.name} (${v.gender}, ${v.accent})` : (id ?? "");
};

/** File name of a voice's listening sample in CURIOUS_HOME/voice-samples. */
export const sampleName = (id: string) => `${id.replace(/\*/g, "").replace(/\+/g, "_")}.wav`;
