import axios from 'axios';

const API_BASE_URL =
  ((import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL) ||
  'http://localhost:8000/api';

export interface SupportedModel {
  id: string;
  label: string;
  default_thinking_level: string;
}

export interface SceneAsset {
  type: string;
  id: string;
  name: string;
  file: string;
}

export interface DMUsage {
  prompt_tokens: number;
  output_tokens: number;
  total_tokens: number;
  turns: number;
}

export interface DMToolEvent {
  tool: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface DMMessage {
  role: 'user' | 'assistant';
  text: string;
  tool_events: DMToolEvent[];
  scene?: SceneAsset;
  timestamp: string;
}

export interface DMStatus {
  configured: boolean;
  model: string;
  thinking_level: string;
  supported_models: SupportedModel[];
  session_id: string;
  current_location: string;
  adventure_part: number;
  active_scene: SceneAsset;
  active_spell_gif: SceneAsset | null;
  usage: DMUsage;
}

export interface DMSessionResponse {
  session_id: string;
  model: string;
  thinking_level: string;
  current_location: string;
  adventure_part: number;
  active_scene: SceneAsset;
  active_spell_gif: SceneAsset | null;
  messages: DMMessage[];
  usage: DMUsage;
  configured: boolean;
  entities: Array<Record<string, unknown>>;
}

export interface DMChatResponse {
  reply: string;
  tool_events: DMToolEvent[];
  active_scene: SceneAsset;
  active_spell_gif: SceneAsset | null;
  entities: Array<Record<string, unknown>>;
  usage: DMUsage;
  model: string;
}

export interface HumblewoodManifest {
  maps: Array<{ id: string; name: string; file: string }>;
  battlemaps: Array<{ id: string; name: string; file: string }>;
  gifs: Array<{ id: string; name: string; file: string }>;
  standees: Array<{ page: number; file: string }>;
}

export interface HumblewoodCompendium {
  races: Array<{ id: string; name: string }>;
  locations: Array<{ id: string; name: string }>;
  spells: Array<{ slug: string; name: string; level_school?: string; gif?: string }>;
  magic_items: Array<{ slug: string; name: string; type_rarity?: string }>;
  bestiary: Array<{ slug: string; name: string; ac?: number; hp?: number; cr?: string }>;
  npcs: Array<{ slug: string; name: string; ac?: number; hp?: number; cr?: string }>;
}

export const fetchDMStatus = async (): Promise<DMStatus> => {
  const { data } = await axios.get(`${API_BASE_URL}/dm/status`);
  return data;
};

export const updateDMConfig = async (payload: {
  model?: string;
  thinking_level?: string;
  current_location?: string;
  adventure_part?: number;
  api_key?: string;
}): Promise<DMStatus> => {
  const { data } = await axios.post(`${API_BASE_URL}/dm/config`, payload);
  return data;
};

export const fetchDMSession = async (): Promise<DMSessionResponse> => {
  const { data } = await axios.get(`${API_BASE_URL}/dm/session`);
  return data;
};

export const startDMSession = async (payload: {
  hero_name: string;
  hero_race: string;
  hero_class: string;
  hero_level?: number;
  adventure_part?: number;
  location?: string;
  clear_test_entities?: boolean;
  opening_narration?: boolean;
}) => {
  const { data } = await axios.post(`${API_BASE_URL}/dm/session/start`, payload);
  return data;
};

export const sendDMMessage = async (
  message: string,
  model?: string
): Promise<DMChatResponse> => {
  const { data } = await axios.post(`${API_BASE_URL}/dm/chat`, { message, model });
  return data;
};

export const fetchHumblewoodManifest = async (): Promise<HumblewoodManifest> => {
  const { data } = await axios.get(`${API_BASE_URL}/humblewood/manifest`);
  return data;
};

export const fetchHumblewoodCompendium = async (): Promise<HumblewoodCompendium> => {
  const { data } = await axios.get(`${API_BASE_URL}/humblewood/compendium`);
  return data;
};

export const spawnHumblewoodCreature = async (payload: {
  creature_name: string;
  display_name?: string;
  x?: number;
  y?: number;
}) => {
  const { data } = await axios.post(`${API_BASE_URL}/humblewood/spawn`, payload);
  return data;
};

export interface TTSStatus {
  available: boolean;
  default_voice: string;
  voices: { id: string; label: string; downloaded: boolean }[];
}

export const fetchTTSStatus = async (): Promise<TTSStatus> => {
  const { data } = await axios.get(`${API_BASE_URL}/tts/status`);
  return data;
};

/** Returns a WAV blob synthesized locally by Piper. */
export const synthesizeSpeech = async (
  text: string,
  voice?: string,
  speed = 1.0
): Promise<Blob> => {
  const { data } = await axios.post(
    `${API_BASE_URL}/tts/speak`,
    { text, voice, speed },
    { responseType: 'blob' }
  );
  return data;
};

export interface Companion {
  id: string;
  name: string;
  race: string;
  role: string;
  canon: boolean;
  voice: string;
  join_part: number;
  personality: string;
  backstory: string;
  recruited: boolean;
  available: boolean;
  state: { attitude: number; notes: string[] } | null;
}

export const fetchCompanions = async (): Promise<{ max_party: number; companions: Companion[] }> => {
  const { data } = await axios.get(`${API_BASE_URL}/companions`);
  return data;
};

export const recruitCompanion = async (companion: string) => {
  const { data } = await axios.post(`${API_BASE_URL}/companions/recruit`, { companion });
  return data;
};

export const dismissCompanion = async (companion: string) => {
  const { data } = await axios.post(`${API_BASE_URL}/companions/dismiss`, { companion });
  return data;
};

export interface SaveSummary {
  slug: string;
  name: string;
  saved_at: string;
  location: string;
  adventure_part: number;
  turns: number;
  companions: string[];
}

export const fetchSaves = async (): Promise<SaveSummary[]> => {
  const { data } = await axios.get(`${API_BASE_URL}/dm/saves`);
  return data.saves;
};

export const saveCampaign = async (name: string): Promise<SaveSummary> => {
  const { data } = await axios.post(`${API_BASE_URL}/dm/saves`, { name });
  return data;
};

export const loadCampaign = async (slug: string) => {
  const { data } = await axios.post(`${API_BASE_URL}/dm/saves/load`, { slug });
  return data;
};

export const deleteCampaignSave = async (slug: string) => {
  const { data } = await axios.delete(`${API_BASE_URL}/dm/saves/${slug}`);
  return data;
};

export interface JournalState {
  journal: string;
  pending_turns: number;
  every_turns: number;
  model: string;
}

export const fetchJournal = async (): Promise<JournalState> => {
  const { data } = await axios.get(`${API_BASE_URL}/dm/journal`);
  return data;
};

export const saveJournal = async (journal: string): Promise<JournalState> => {
  const { data } = await axios.put(`${API_BASE_URL}/dm/journal`, { journal });
  return data;
};

export const refreshJournal = async (): Promise<JournalState> => {
  const { data } = await axios.post(`${API_BASE_URL}/dm/journal/refresh`);
  return data;
};
