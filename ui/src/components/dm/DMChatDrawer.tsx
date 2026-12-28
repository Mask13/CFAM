import * as React from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Collapse,
  Dialog,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Popover,
  Select,
  Stack,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import CloseIcon from '@mui/icons-material/Close';
import KeyIcon from '@mui/icons-material/Key';
import SendIcon from '@mui/icons-material/Send';
import SaveIcon from '@mui/icons-material/Save';
import DeleteIcon from '@mui/icons-material/Delete';
import VolumeUpIcon from '@mui/icons-material/VolumeUp';
import StopCircleIcon from '@mui/icons-material/StopCircle';
import RecordVoiceOverIcon from '@mui/icons-material/RecordVoiceOver';
import { useSnapshot } from 'valtio';

import {
  JournalState,
  fetchJournal,
  saveJournal,
  refreshJournal,
  SaveSummary,
  fetchSaves,
  saveCampaign,
  loadCampaign,
  deleteCampaignSave,
  Companion,
  fetchCompanions,
  recruitCompanion,
  dismissCompanion,
  synthesizeSpeech,
  DMMessage,
  DMStatus,
  DMToolEvent,
  HumblewoodCompendium,
  HumblewoodManifest,
  SceneAsset,
  fetchDMSession,
  fetchDMStatus,
  fetchHumblewoodCompendium,
  fetchHumblewoodManifest,
  sendDMMessage,
  spawnHumblewoodCreature,
  startDMSession,
  updateDMConfig,
} from '../../api/dmApi';
import { battlemapActions } from '../../store';
import { eventQueueStore } from '../../store/eventQueueStore';

const DRAWER_WIDTH = 410;
const EVENTQ_OPEN_WIDTH = 350;
const EVENTQ_COLLAPSED_WIDTH = 40;

const HUMBLEWOOD_CLASSES = [
  'Fighter',
  'Ranger',
  'Rogue',
  'Cleric',
  'Bard',
  'Wizard',
  'Barbarian',
  'Druid',
];

const QUICK_PROMPTS = [
  'Look around',
  'Check party status',
  'Roll Perception',
];

const ToolActivityList: React.FC<{ events: DMToolEvent[] }> = ({ events }) => {
  const [open, setOpen] = React.useState(false);
  if (!events || events.length === 0) return null;
  return (
    <Box sx={{ mt: 0.75 }}>
      <Chip
        size="small"
        variant="outlined"
        label={`${events.length} tool call${events.length > 1 ? 's' : ''}`}
        onClick={() => setOpen((v) => !v)}
        sx={{ height: 20, fontSize: 11, cursor: 'pointer' }}
      />
      <Collapse in={open}>
        <Stack spacing={0.5} sx={{ mt: 0.5 }}>
          {events.map((ev, idx) => (
            <Box
              key={idx}
              sx={{
                p: 0.75,
                borderRadius: 1,
                bgcolor: 'rgba(255,255,255,0.05)',
                fontSize: 11,
                fontFamily: 'monospace',
                wordBreak: 'break-word',
              }}
            >
              <strong>{ev.tool}</strong>({JSON.stringify(ev.args)}) →{' '}
              {JSON.stringify(ev.result).slice(0, 260)}
            </Box>
          ))}
        </Stack>
      </Collapse>
    </Box>
  );
};

const SPEAKER_RE = /^\[([^\]]+)\]:\s*(.*)$/;

/** Split a DM reply into narration + companion lines, tagging each with a speaker. */
function splitSpeakers(text: string): { speaker: string | null; text: string }[] {
  const out: { speaker: string | null; text: string }[] = [];
  for (const line of text.split('\n')) {
    const m = line.match(SPEAKER_RE);
    if (m) out.push({ speaker: m[1].trim(), text: m[2] });
    else if (line.trim()) out.push({ speaker: null, text: line });
  }
  return out;
}

const DMChatDrawer: React.FC = () => {
  const eventQSnap = useSnapshot(eventQueueStore);
  const rightOffset = eventQSnap.isCollapsed ? EVENTQ_COLLAPSED_WIDTH : EVENTQ_OPEN_WIDTH;

  const [isOpen, setIsOpen] = React.useState(true);
  const [tab, setTab] = React.useState(0);
  const [autoNarrate, setAutoNarrate] = React.useState<boolean>(
    () => localStorage.getItem('cfam_auto_narrate') === '1'
  );
  const [companions, setCompanions] = React.useState<Companion[]>([]);
  const [maxParty, setMaxParty] = React.useState(3);
  const [partyError, setPartyError] = React.useState<string | null>(null);
  const loadCompanions = React.useCallback(async () => {
    try {
      const r = await fetchCompanions();
      setCompanions(r.companions);
      setMaxParty(r.max_party);
    } catch {
      /* backend may be offline */
    }
  }, []);
  React.useEffect(() => {
    void loadCompanions();
  }, [loadCompanions]);
  const companionsRef = React.useRef<Companion[]>([]);
  companionsRef.current = companions;
  const speakTokenRef = React.useRef(0);
  const [speakingIdx, setSpeakingIdx] = React.useState<number | null>(null);
  const audioRef = React.useRef<HTMLAudioElement | null>(null);

  const stopSpeaking = React.useCallback(() => {
    speakTokenRef.current += 1;
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    window.speechSynthesis?.cancel();
    setSpeakingIdx(null);
  }, []);

  const playBlob = (blob: Blob) =>
    new Promise<void>((resolve, reject) => {
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        URL.revokeObjectURL(url);
        resolve();
      };
      audio.onerror = () => reject(new Error('playback failed'));
      audio.play().catch(reject);
    });

  const speak = React.useCallback(
    async (text: string, idx: number | null) => {
      stopSpeaking();
      const token = speakTokenRef.current;
      setSpeakingIdx(idx);
      // Each companion line is read in that companion's own voice.
      const segments = splitSpeakers(text);
      try {
        for (const seg of segments) {
          if (token !== speakTokenRef.current) return;
          const comp = seg.speaker
            ? companionsRef.current.find(
                (c) =>
                  c.name.toLowerCase() === seg.speaker!.toLowerCase() ||
                  c.name.toLowerCase().startsWith(seg.speaker!.toLowerCase())
              )
            : undefined;
          const blob = await synthesizeSpeech(seg.text, comp?.voice);
          if (token !== speakTokenRef.current) return;
          await playBlob(blob);
        }
      } catch {
        if (token === speakTokenRef.current && window.speechSynthesis) {
          const u = new SpeechSynthesisUtterance(text.replace(/\[[^\]]+\]:\s*/g, ''));
          u.onend = () => setSpeakingIdx(null);
          window.speechSynthesis.speak(u);
          return;
        }
      }
      if (token === speakTokenRef.current) setSpeakingIdx(null);
    },
    [stopSpeaking]
  );

  const toggleAutoNarrate = () => {
    const next = !autoNarrate;
    setAutoNarrate(next);
    localStorage.setItem('cfam_auto_narrate', next ? '1' : '0');
    if (!next) stopSpeaking();
  };
  const [visualTab, setVisualTab] = React.useState(0);

  const [status, setStatus] = React.useState<DMStatus | null>(null);
  const [messages, setMessages] = React.useState<DMMessage[]>([]);
  const [activeScene, setActiveScene] = React.useState<SceneAsset>({
    type: 'map',
    id: 'world',
    name: 'World',
    file: '/humblewood/maps/World-Map.png',
  });
  const [activeGif, setActiveGif] = React.useState<SceneAsset | null>(null);
  const [manifest, setManifest] = React.useState<HumblewoodManifest | null>(null);
  const [compendium, setCompendium] = React.useState<HumblewoodCompendium | null>(null);

  const [input, setInput] = React.useState('');
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [lightboxAsset, setLightboxAsset] = React.useState<SceneAsset | null>(null);

  // Campaign starter controls
  const [heroName, setHeroName] = React.useState('Pip');
  const [heroRace, setHeroRace] = React.useState('Corvum');
  const [heroClass, setHeroClass] = React.useState('Ranger');

  // Spawner controls
  const [selectedCreature, setSelectedCreature] = React.useState('Ashsnake');
  const [spawnX, setSpawnX] = React.useState(16);
  const [spawnY, setSpawnY] = React.useState(10);

  // API key popover
  const [journalState, setJournalState] = React.useState<JournalState | null>(null);
  const [journalText, setJournalText] = React.useState('');
  const [journalBusy, setJournalBusy] = React.useState(false);
  const [journalMsg, setJournalMsg] = React.useState<string | null>(null);
  const loadJournal = React.useCallback(async () => {
    try {
      const j = await fetchJournal();
      setJournalState(j);
      setJournalText(j.journal);
    } catch {
      /* ignore */
    }
  }, []);
  const [saveAnchor, setSaveAnchor] = React.useState<HTMLElement | null>(null);
  const [saves, setSaves] = React.useState<SaveSummary[]>([]);
  const [saveName, setSaveName] = React.useState('');
  const [saveMsg, setSaveMsg] = React.useState<string | null>(null);
  const refreshSaves = React.useCallback(async () => {
    try {
      setSaves(await fetchSaves());
    } catch {
      /* ignore */
    }
  }, []);
  const [keyAnchor, setKeyAnchor] = React.useState<HTMLElement | null>(null);
  const [apiKeyDraft, setApiKeyDraft] = React.useState('');

  const bottomRef = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    if (tab === 3) void loadJournal();
  }, [tab, loadJournal]);

  const handleSave = async () => {
    const name = saveName.trim();
    if (!name) return;
    try {
      const r = await saveCampaign(name);
      setSaveMsg(`Saved "${r.name}"`);
      await refreshSaves();
    } catch {
      setSaveMsg('Save failed');
    }
  };
  const handleLoad = async (slug: string) => {
    try {
      stopSpeaking();
      const sess = await loadCampaign(slug);
      setMessages(sess.messages || []);
      if (sess.active_scene) setActiveScene(sess.active_scene);
      setActiveGif(sess.active_spell_gif || null);
      setStatus((prev) => (prev ? { ...prev, usage: sess.usage, model: sess.model } : prev));
      await loadCompanions();
      await loadJournal();
      await refreshBattlemap();
      setSaveMsg('Campaign loaded');
      setSaveAnchor(null);
    } catch {
      setSaveMsg('Load failed');
    }
  };
  const handleDeleteSave = async (slug: string) => {
    await deleteCampaignSave(slug);
    await refreshSaves();
  };

  const refreshBattlemap = React.useCallback(async () => {
    try {
      await Promise.all([
        battlemapActions.fetchGridSnapshot(),
        battlemapActions.fetchEntitySummaries(),
      ]);
    } catch {
      // Non-fatal if canvas polling handles it
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [st, sess, mf, comp] = await Promise.all([
          fetchDMStatus(),
          fetchDMSession(),
          fetchHumblewoodManifest(),
          fetchHumblewoodCompendium(),
        ]);
        if (!active) return;
        setStatus(st);
        setMessages(sess.messages || []);
        if (sess.active_scene) setActiveScene(sess.active_scene);
        setActiveGif(sess.active_spell_gif || null);
        setManifest(mf);
        setCompendium(comp);
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error
              ? `DM API unreachable: ${err.message}`
              : 'Failed to connect to DM backend'
          );
        }
      }
    };
    load();
    return () => {
      active = false;
    };
  }, []);

  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const handleModelChange = async (newModel: string) => {
    try {
      const updated = await updateDMConfig({ model: newModel });
      setStatus(updated);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to change model');
    }
  };

  const handleSaveApiKey = async () => {
    try {
      const updated = await updateDMConfig({ api_key: apiKeyDraft });
      setStatus(updated);
      setApiKeyDraft('');
      setKeyAnchor(null);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to set API key');
    }
  };

  const handleStartCampaign = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await startDMSession({
        hero_name: heroName.trim() || 'Pip',
        hero_race: heroRace,
        hero_class: heroClass,
        adventure_part: 1,
        location: 'Meadowfen',
        clear_test_entities: false,
        opening_narration: Boolean(status?.configured),
      });
      setMessages(res.session.messages || []);
      setActiveScene(res.session.active_scene || activeScene);
      setActiveGif(res.session.active_spell_gif || null);
      const st = await fetchDMStatus();
      setStatus(st);
      await refreshBattlemap();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || (err instanceof Error ? err.message : 'Failed to start campaign'));
    } finally {
      setLoading(false);
    }
  };

  const handleSend = async (promptOverride?: string) => {
    const text = (promptOverride ?? input).trim();
    if (!text || loading) return;
    if (!promptOverride) setInput('');
    setError(null);

    const optimistic: DMMessage = {
      role: 'user',
      text,
      tool_events: [],
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimistic]);
    setLoading(true);

    try {
      const res = await sendDMMessage(text, status?.model);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.reply,
          tool_events: res.tool_events || [],
          scene: res.active_scene,
          timestamp: new Date().toISOString(),
        },
      ]);
      if (autoNarrate && res.reply) void speak(res.reply, null);
      if (res.active_scene) setActiveScene(res.active_scene);
      if (res.active_spell_gif) setActiveGif(res.active_spell_gif);
      setStatus((prev) => (prev ? { ...prev, usage: res.usage, model: res.model } : prev));
      const mutated = (res.tool_events || []).some((e) =>
        ['spawn_creature', 'resolve_attack', 'adjust_entity_hp'].includes(e.tool)
      );
      if (mutated) {
        await refreshBattlemap();
      }
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || (err instanceof Error ? err.message : 'DM request failed'));
    } finally {
      setLoading(false);
    }
  };

  const handleSpawn = async () => {
    if (!selectedCreature) return;
    setError(null);
    try {
      await spawnHumblewoodCreature({
        creature_name: selectedCreature,
        x: spawnX,
        y: spawnY,
      });
      await refreshBattlemap();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || 'Failed to spawn creature');
    }
  };

  const allCreatures = React.useMemo(() => {
    if (!compendium) return [];
    return [
      ...compendium.bestiary.map((c) => ({ ...c, group: 'Bestiary' })),
      ...compendium.npcs.map((c) => ({ ...c, group: 'NPC' })),
    ];
  }, [compendium]);

  const galleryAssets: SceneAsset[] = React.useMemo(() => {
    if (!manifest) return [];
    if (visualTab === 0) {
      return manifest.maps.map((m) => ({ type: 'map', ...m }));
    }
    if (visualTab === 1) {
      return manifest.battlemaps.map((b) => ({ type: 'battlemap', ...b }));
    }
    return manifest.gifs.map((g) => ({ type: 'gif', ...g }));
  }, [manifest, visualTab]);

  return (
    <>
      <Box
        sx={{
          position: 'fixed',
          top: { xs: 56, sm: 64 },
          bottom: 0,
          right: { xs: 0, sm: `${rightOffset}px` },
          left: { xs: isOpen ? 0 : 'auto', sm: 'auto' },
          width: isOpen ? { xs: '100%', sm: `${DRAWER_WIDTH}px` } : '0px',
          transition: 'right 0.3s ease-in-out, width 0.25s ease-in-out',
          zIndex: { xs: 1300, sm: 1150 },
          display: 'flex',
        }}
      >
        {/* Collapse / Open handle */}
        <Paper
          onClick={() => setIsOpen((v) => !v)}
          sx={{
            position: 'absolute',
            left: -38,
            top: '22%',
            width: 38,
            height: 92,
            display: { xs: isOpen ? 'none' : 'flex', sm: 'flex' },
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            cursor: 'pointer',
            borderTopLeftRadius: 8,
            borderBottomLeftRadius: 8,
            border: 1,
            borderRight: 0,
            borderColor: 'divider',
            bgcolor: '#121212',
          }}
        >
          <Tooltip title={isOpen ? 'Hide Gemini DM' : 'Open Gemini DM'} placement="left">
            <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <AutoAwesomeIcon fontSize="small" color="primary" />
              {isOpen ? <ChevronRightIcon fontSize="small" /> : <ChevronLeftIcon fontSize="small" />}
            </Box>
          </Tooltip>
        </Paper>

        {isOpen && (
          <Paper
            elevation={4}
            sx={{
              width: '100%',
              height: '100%',
              display: 'flex',
              flexDirection: 'column',
              borderLeft: { xs: 0, sm: 1 },
              borderColor: 'divider',
              bgcolor: '#0d0f12',
              overflow: 'hidden',
            }}
          >
            {/* Header */}
            <Box sx={{ p: 1.5, borderBottom: 1, borderColor: 'divider' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                <AutoAwesomeIcon fontSize="small" sx={{ color: '#ffb74d' }} />
                <Typography variant="subtitle1" fontWeight={700} sx={{ flexGrow: 1 }}>
                  Humblewood Gemini DM
                </Typography>
                <Chip
                  size="small"
                  label={`Tokens: ${status?.usage?.total_tokens ?? 0}`}
                  sx={{ fontSize: 11, height: 22 }}
                />
                <Tooltip title="Set Gemini API Key (session memory only)">
                  <IconButton
                    size="small"
                    color={status?.configured ? 'success' : 'warning'}
                    onClick={(e) => setKeyAnchor(e.currentTarget)}
                  >
                    <KeyIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
                <Tooltip title={autoNarrate ? 'Auto-narrate ON (local voice)' : 'Auto-narrate OFF'}>
                  <IconButton
                    size="small"
                    color={autoNarrate ? 'success' : 'default'}
                    onClick={toggleAutoNarrate}
                  >
                    <RecordVoiceOverIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
                <Tooltip title="Save / Load campaign">
                  <IconButton
                    size="small"
                    onClick={(e) => {
                      setSaveAnchor(e.currentTarget);
                      setSaveMsg(null);
                      void refreshSaves();
                    }}
                  >
                    <SaveIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </Box>

              <FormControl fullWidth size="small">
                <InputLabel>Gemini Model</InputLabel>
                <Select
                  label="Gemini Model"
                  value={status?.model || 'gemini-4-hydrogen'}
                  onChange={(e) => handleModelChange(String(e.target.value))}
                >
                  {(
                    status?.supported_models || [
                      {
                        id: 'gemini-4-hydrogen',
                        label: 'Gemini 4 Hydrogen (Recommended)',
                        default_thinking_level: 'low',
                      },
                      {
                        id: 'gemini-3.5-flash-lite',
                        label: 'Gemini 3.5 Flash-Lite (Lowest cost)',
                        default_thinking_level: 'minimal',
                      },
                      {
                        id: 'gemini-helium',
                        label: 'Gemini Helium (Hydrogen successor)',
                        default_thinking_level: 'low',
                      },
                    ]
                  ).map((m) => (
                    <MenuItem key={m.id} value={m.id}>
                      {m.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              {!status?.configured && (
                <Alert severity="info" sx={{ mt: 1, py: 0.25, fontSize: 12 }}>
                  Add <code>GEMINI_API_KEY</code> to <code>.env</code> or click the key icon to chat.
                </Alert>
              )}
              {error && (
                <Alert
                  severity="error"
                  onClose={() => setError(null)}
                  sx={{ mt: 1, py: 0.25, fontSize: 12 }}
                >
                  {error}
                </Alert>
              )}
            </Box>

            <Tabs
              value={tab}
              onChange={(_, v) => setTab(v)}
              variant="fullWidth"
              sx={{ borderBottom: 1, borderColor: 'divider', minHeight: 38 }}
            >
              <Tab label="DM Chat" sx={{ minHeight: 38, py: 0.5 }} />
              <Tab label="Visuals & Spawn" sx={{ minHeight: 38, py: 0.5 }} />
              <Tab label="Party" sx={{ minHeight: 38, py: 0.5 }} />
              <Tab label="Journal" sx={{ minHeight: 38, py: 0.5 }} />
            </Tabs>

            {tab === 3 ? (
              <Box sx={{ p: 1.5, display: 'flex', flexDirection: 'column', flex: 1, overflow: 'hidden' }}>
                <Typography variant="caption" color="text.secondary">
                  Rolling campaign memory the DM reads at session start and every ~15 turns (updated every{' '}
                  {journalState?.every_turns ?? 4} turns by {journalState?.model ?? 'a cheap model'};
                  {` ${journalState?.pending_turns ?? 0} turns pending`}). Edit it freely: it is the DM's
                  long-term baseline and is stored in your saves.
                </Typography>
                <TextField
                  multiline
                  fullWidth
                  value={journalText}
                  onChange={(e) => setJournalText(e.target.value)}
                  placeholder="The journal fills in as you play..."
                  sx={{ my: 1, flex: 1, overflow: 'auto', '& textarea': { fontSize: 12, fontFamily: 'monospace' } }}
                />
                {journalMsg && (
                  <Typography variant="caption" color="success.light">
                    {journalMsg}
                  </Typography>
                )}
                <Stack direction="row" spacing={1}>
                  <Button
                    variant="contained"
                    size="small"
                    disabled={journalBusy}
                    onClick={async () => {
                      setJournalBusy(true);
                      try {
                        setJournalState(await saveJournal(journalText));
                        setJournalMsg('Journal saved');
                      } finally {
                        setJournalBusy(false);
                      }
                    }}
                  >
                    Save edits
                  </Button>
                  <Button
                    variant="outlined"
                    size="small"
                    disabled={journalBusy || !status?.configured}
                    onClick={async () => {
                      setJournalBusy(true);
                      setJournalMsg(null);
                      try {
                        const j = await refreshJournal();
                        setJournalState(j);
                        setJournalText(j.journal);
                        setJournalMsg('Journal updated from recent turns');
                      } catch (err: unknown) {
                        const d = (err as { response?: { data?: { detail?: string } } })?.response
                          ?.data?.detail;
                        setJournalMsg(d || 'Update failed');
                      } finally {
                        setJournalBusy(false);
                      }
                    }}
                  >
                    Update now
                  </Button>
                </Stack>
              </Box>
            ) : null}
            {tab === 2 ? (
              <Box sx={{ p: 1.5, overflowY: 'auto', flex: 1 }}>
                <Typography variant="caption" color="text.secondary">
                  Companions ({companions.filter((c) => c.recruited).length}/{maxParty}). The DM voices
                  them in chat, remembers what happens, and plays their combat turns.
                </Typography>
                {partyError && (
                  <Alert severity="warning" sx={{ my: 1 }} onClose={() => setPartyError(null)}>
                    {partyError}
                  </Alert>
                )}
                <Stack spacing={1} sx={{ mt: 1 }}>
                  {companions.map((c) => (
                    <Paper key={c.id} variant="outlined" sx={{ p: 1 }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                        <Typography variant="subtitle2" sx={{ flex: 1 }}>
                          {c.name}
                        </Typography>
                        <Chip size="small" label={`${c.race} · join pt ${c.join_part}`} />
                      </Box>
                      <Typography variant="caption" color="primary.light" display="block">
                        {c.role}
                        {c.canon ? '' : ' (campaign original)'}
                      </Typography>
                      <Typography variant="caption" color="text.secondary" display="block" sx={{ my: 0.5 }}>
                        {c.personality.split('. (Companion')[0]}
                      </Typography>
                      {c.recruited && c.state && (
                        <Typography variant="caption" display="block" sx={{ mb: 0.5 }}>
                          Attitude {c.state.attitude >= 0 ? '+' : ''}
                          {c.state.attitude}
                          {c.state.notes.length > 0 && ` · "${c.state.notes[c.state.notes.length - 1]}"`}
                        </Typography>
                      )}
                      <Button
                        size="small"
                        variant={c.recruited ? 'outlined' : 'contained'}
                        color={c.recruited ? 'warning' : 'primary'}
                        onClick={async () => {
                          try {
                            setPartyError(null);
                            if (c.recruited) await dismissCompanion(c.id);
                            else await recruitCompanion(c.id);
                            await loadCompanions();
                            await refreshBattlemap();
                          } catch (err: unknown) {
                            const d = (err as { response?: { data?: { detail?: string } } })?.response
                              ?.data?.detail;
                            setPartyError(d || 'Could not update the party');
                          }
                        }}
                      >
                        {c.recruited ? 'Dismiss' : 'Recruit'}
                      </Button>
                    </Paper>
                  ))}
                </Stack>
              </Box>
            ) : null}
            {tab === 0 ? (
              <Box sx={{ display: 'flex', flexDirection: 'column', flex: 1, overflow: 'hidden' }}>
                {/* Active scene card */}
                <Box
                  sx={{
                    px: 1.5,
                    py: 1,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 1.25,
                    borderBottom: 1,
                    borderColor: 'divider',
                    bgcolor: 'rgba(255,255,255,0.02)',
                  }}
                >
                  <Box
                    component="img"
                    src={activeScene.file}
                    alt={activeScene.name}
                    onClick={() => setLightboxAsset(activeScene)}
                    sx={{
                      width: 68,
                      height: 46,
                      objectFit: 'cover',
                      borderRadius: 1,
                      cursor: 'pointer',
                      border: '1px solid rgba(255,255,255,0.2)',
                    }}
                  />
                  <Box sx={{ flex: 1, minWidth: 0 }}>
                    <Typography variant="caption" color="text.secondary" display="block">
                      Active Scene ({activeScene.type})
                    </Typography>
                    <Typography variant="body2" noWrap fontWeight={600}>
                      {activeScene.name}
                    </Typography>
                  </Box>
                  {activeGif && (
                    <Tooltip title={`View spell GIF: ${activeGif.name}`}>
                      <Box
                        component="img"
                        src={activeGif.file}
                        alt={activeGif.name}
                        onClick={() => setLightboxAsset(activeGif)}
                        sx={{
                          width: 44,
                          height: 44,
                          objectFit: 'cover',
                          borderRadius: 1,
                          cursor: 'pointer',
                          border: '1px solid #ffb74d',
                        }}
                      />
                    </Tooltip>
                  )}
                </Box>

                {/* Quick-start Humblewood bar */}
                <Box sx={{ px: 1.5, py: 1, borderBottom: 1, borderColor: 'divider' }}>
                  <Stack direction="row" spacing={0.75} sx={{ mb: 0.75 }}>
                    <TextField
                      size="small"
                      label="Hero"
                      value={heroName}
                      onChange={(e) => setHeroName(e.target.value)}
                      sx={{ flex: 1 }}
                    />
                    <FormControl size="small" sx={{ width: 105 }}>
                      <InputLabel>Race</InputLabel>
                      <Select
                        label="Race"
                        value={heroRace}
                        onChange={(e) => setHeroRace(String(e.target.value))}
                      >
                        {(compendium?.races || [{ id: 'corvum', name: 'Corvum' }]).map((r) => (
                          <MenuItem key={r.id} value={r.name}>
                            {r.name}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                    <FormControl size="small" sx={{ width: 96 }}>
                      <InputLabel>Class</InputLabel>
                      <Select
                        label="Class"
                        value={heroClass}
                        onChange={(e) => setHeroClass(String(e.target.value))}
                      >
                        {HUMBLEWOOD_CLASSES.map((c) => (
                          <MenuItem key={c} value={c}>
                            {c}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Stack>
                  <Button
                    fullWidth
                    size="small"
                    variant="outlined"
                    onClick={handleStartCampaign}
                    disabled={loading}
                  >
                    Start Part 1: Meadowfen
                  </Button>
                </Box>

                {/* Chat transcript */}
                <Box sx={{ flex: 1, overflowY: 'auto', p: 1.5 }}>
                  <Stack spacing={1.25}>
                    {messages.length === 0 && (
                      <Typography variant="body2" color="text.secondary">
                        Click <strong>Start Part 1: Meadowfen</strong> or send a message below to
                        begin your Humblewood adventure.
                      </Typography>
                    )}
                    {messages.map((m, idx) => (
                      <Box
                        key={idx}
                        sx={{
                          alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                          maxWidth: '92%',
                          p: 1.25,
                          borderRadius: 2,
                          bgcolor:
                            m.role === 'user' ? 'rgba(66,165,245,0.2)' : 'rgba(255,255,255,0.06)',
                          border: '1px solid',
                          borderColor:
                            m.role === 'user'
                              ? 'rgba(66,165,245,0.4)'
                              : 'rgba(255,255,255,0.1)',
                        }}
                      >
                        <Typography
                          variant="caption"
                          color={m.role === 'user' ? 'primary.light' : '#ffb74d'}
                          fontWeight={700}
                          display="block"
                          sx={{ mb: 0.25 }}
                        >
                          {m.role === 'user' ? 'Player' : 'Dungeon Master'}
                        </Typography>
                        {m.role === 'assistant' ? (
                          splitSpeakers(m.text).map((seg, k) =>
                            seg.speaker ? (
                              <Typography
                                key={k}
                                variant="body2"
                                sx={{ pl: 1, my: 0.5, borderLeft: '3px solid #81c784' }}
                              >
                                <strong style={{ color: '#a5d6a7' }}>{seg.speaker}:</strong> {seg.text}
                              </Typography>
                            ) : (
                              <Typography key={k} variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                                {seg.text}
                              </Typography>
                            )
                          )
                        ) : (
                          <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                            {m.text}
                          </Typography>
                        )}
                        {m.role === 'assistant' && (
                          <Tooltip title={speakingIdx === idx ? 'Stop' : 'Read aloud'}>
                            <IconButton
                              size="small"
                              onClick={() => (speakingIdx === idx ? stopSpeaking() : speak(m.text, idx))}
                            >
                              {speakingIdx === idx ? (
                                <StopCircleIcon fontSize="small" />
                              ) : (
                                <VolumeUpIcon fontSize="small" />
                              )}
                            </IconButton>
                          </Tooltip>
                        )}
                        <ToolActivityList events={m.tool_events} />
                      </Box>
                    ))}
                    {loading && (
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                        <CircularProgress size={16} />
                        <Typography variant="caption" color="text.secondary">
                          DM is thinking &amp; rolling dice...
                        </Typography>
                      </Box>
                    )}
                    <div ref={bottomRef} />
                  </Stack>
                </Box>

                {/* Quick actions + input */}
                <Box sx={{ p: 1.25, borderTop: 1, borderColor: 'divider' }}>
                  <Stack direction="row" spacing={0.5} sx={{ mb: 0.75, flexWrap: 'wrap' }}>
                    {QUICK_PROMPTS.map((q) => (
                      <Chip
                        key={q}
                        size="small"
                        label={q}
                        onClick={() => handleSend(q)}
                        disabled={loading}
                        sx={{ fontSize: 11, height: 22 }}
                      />
                    ))}
                  </Stack>
                  <Stack direction="row" spacing={0.75}>
                    <TextField
                      fullWidth
                      size="small"
                      placeholder="What do you do?"
                      value={input}
                      onChange={(e) => setInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault();
                          handleSend();
                        }
                      }}
                    />
                    <IconButton
                      color="primary"
                      onClick={() => handleSend()}
                      disabled={loading || !input.trim()}
                    >
                      <SendIcon />
                    </IconButton>
                  </Stack>
                </Box>
              </Box>
            ) : tab === 1 ? (
              <Box sx={{ flex: 1, overflowY: 'auto', p: 1.5 }}>
                {/* Spawner */}
                <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>
                  Spawn Humblewood Creature / NPC
                </Typography>
                <FormControl fullWidth size="small" sx={{ mb: 1 }}>
                  <InputLabel>Creature or NPC</InputLabel>
                  <Select
                    label="Creature or NPC"
                    value={selectedCreature}
                    onChange={(e) => setSelectedCreature(String(e.target.value))}
                  >
                    {allCreatures.map((c) => (
                      <MenuItem key={`${c.group}-${c.slug}`} value={c.name}>
                        [{c.group}] {c.name} {c.cr ? `(CR ${c.cr.split(' ')[0]})` : ''}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
                <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
                  <TextField
                    size="small"
                    type="number"
                    label="X"
                    value={spawnX}
                    onChange={(e) => setSpawnX(Number(e.target.value))}
                    sx={{ width: 80 }}
                  />
                  <TextField
                    size="small"
                    type="number"
                    label="Y"
                    value={spawnY}
                    onChange={(e) => setSpawnY(Number(e.target.value))}
                    sx={{ width: 80 }}
                  />
                  <Button variant="contained" size="small" onClick={handleSpawn} sx={{ flex: 1 }}>
                    Spawn on Map
                  </Button>
                </Stack>

                <Divider sx={{ my: 1.5 }} />

                {/* Visual gallery */}
                <Tabs
                  value={visualTab}
                  onChange={(_, v) => setVisualTab(v)}
                  variant="fullWidth"
                  sx={{ mb: 1, minHeight: 34 }}
                >
                  <Tab label="Maps (4)" sx={{ minHeight: 34, fontSize: 12 }} />
                  <Tab label="Battlemaps (7)" sx={{ minHeight: 34, fontSize: 12 }} />
                  <Tab label="Spell GIFs (10)" sx={{ minHeight: 34, fontSize: 12 }} />
                </Tabs>
                <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1 }}>
                  {galleryAssets.map((asset) => (
                    <Paper
                      key={`${asset.type}-${asset.id}`}
                      sx={{
                        p: 0.5,
                        cursor: 'pointer',
                        border: '1px solid',
                        borderColor:
                          activeScene.file === asset.file ? '#ffb74d' : 'rgba(255,255,255,0.12)',
                      }}
                      onClick={() => {
                        if (asset.type === 'gif') {
                          setActiveGif(asset);
                        } else {
                          setActiveScene(asset);
                        }
                        setLightboxAsset(asset);
                      }}
                    >
                      <Box
                        component="img"
                        src={asset.file}
                        alt={asset.name}
                        sx={{ width: '100%', height: 90, objectFit: 'cover', borderRadius: 0.5 }}
                      />
                      <Typography variant="caption" noWrap display="block" sx={{ mt: 0.25 }}>
                        {asset.name}
                      </Typography>
                    </Paper>
                  ))}
                </Box>
              </Box>
            ) : null}
          </Paper>
        )}
      </Box>

      {/* Save / Load Popover */}
      <Popover
        open={Boolean(saveAnchor)}
        anchorEl={saveAnchor}
        onClose={() => setSaveAnchor(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        <Box sx={{ p: 2, width: 320 }}>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>
            Save campaign
          </Typography>
          <Stack direction="row" spacing={1}>
            <TextField
              size="small"
              fullWidth
              placeholder="Save name"
              value={saveName}
              onChange={(e) => setSaveName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSave()}
            />
            <Button variant="contained" size="small" onClick={handleSave} disabled={!saveName.trim()}>
              Save
            </Button>
          </Stack>
          {saveMsg && (
            <Typography variant="caption" color="success.light" display="block" sx={{ mt: 0.5 }}>
              {saveMsg}
            </Typography>
          )}
          <Divider sx={{ my: 1.5 }} />
          <Typography variant="subtitle2" sx={{ mb: 0.5 }}>
            Load campaign
          </Typography>
          {saves.length === 0 && (
            <Typography variant="caption" color="text.secondary">
              No saves yet.
            </Typography>
          )}
          <Stack spacing={0.75} sx={{ maxHeight: 260, overflowY: 'auto' }}>
            {saves.map((sv) => (
              <Paper key={sv.slug} variant="outlined" sx={{ p: 0.75, display: 'flex', alignItems: 'center', gap: 0.5 }}>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography variant="body2" noWrap fontWeight={600}>
                    {sv.name}
                  </Typography>
                  <Typography variant="caption" color="text.secondary" noWrap display="block">
                    {sv.location} · Part {sv.adventure_part} · {sv.turns} turns ·{' '}
                    {new Date(sv.saved_at).toLocaleString()}
                  </Typography>
                </Box>
                <Button size="small" onClick={() => handleLoad(sv.slug)}>
                  Load
                </Button>
                <IconButton size="small" onClick={() => handleDeleteSave(sv.slug)}>
                  <DeleteIcon fontSize="small" />
                </IconButton>
              </Paper>
            ))}
          </Stack>
        </Box>
      </Popover>

      {/* API Key Popover */}
      <Popover
        open={Boolean(keyAnchor)}
        anchorEl={keyAnchor}
        onClose={() => setKeyAnchor(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        <Box sx={{ p: 2, width: 290 }}>
          <Typography variant="subtitle2" gutterBottom>
            Gemini API Key (in-memory only)
          </Typography>
          <TextField
            fullWidth
            size="small"
            type="password"
            placeholder="AIza..."
            value={apiKeyDraft}
            onChange={(e) => setApiKeyDraft(e.target.value)}
            sx={{ mb: 1 }}
          />
          <Button fullWidth variant="contained" size="small" onClick={handleSaveApiKey}>
            Save for Session
          </Button>
        </Box>
      </Popover>

      {/* Fullscreen Lightbox */}
      <Dialog
        open={Boolean(lightboxAsset)}
        onClose={() => setLightboxAsset(null)}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span>{lightboxAsset?.name}</span>
          <IconButton onClick={() => setLightboxAsset(null)}>
            <CloseIcon />
          </IconButton>
        </DialogTitle>
        <DialogContent>
          {lightboxAsset && (
            <Box
              component="img"
              src={lightboxAsset.file}
              alt={lightboxAsset.name}
              sx={{ width: '100%', maxHeight: '78vh', objectFit: 'contain' }}
            />
          )}
        </DialogContent>
      </Dialog>
    </>
  );
};

export default DMChatDrawer;
