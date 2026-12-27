# CFAM — Humblewood D&D 5e AI Dungeon Master

This project transforms the original `CFAM` prototype (archived in `legacy/`) into a full D&D 5e Dungeon Master tailored for the **Humblewood** campaign setting.

## Credits & Base Engine

The core D&D 5e game engine, API server, and tabletop UI in this repository are based on **[`furlat/dnd_engine`](https://github.com/furlat/dnd_engine)** by **Cynde** (licensed under the [MIT License](LICENSE)).

## Setup After Downloading

### One-Click Setup & Launch (Windows)
After downloading and extracting (or cloning) the repo, double-click **[`start_humblewood.bat`](start_humblewood.bat)**. It will automatically:
1. Check that Python 3.10+ and Node.js 18+ are installed.
2. Create `.venv` and install backend dependencies (`requirements.txt`).
3. Create `.env` from `.env.example` if missing (add your `GEMINI_API_KEY` there to persist it, or use the key icon inside the app).
4. Install frontend dependencies (`ui/node_modules`).
5. Launch both the FastAPI backend and React/Vite UI in separate windows and open **`http://localhost:3000`** in your browser.

To stop the app, close the **CFAM Backend** and **CFAM Frontend** windows. If you prefer manual setup (or are on macOS/Linux), follow the steps below.

### Prerequisites
- **Python 3.10+** (tested with Python 3.12)
- **Node.js 18+** (tested with Node.js 22) and **npm**
- A **Gemini API key** from [Google AI Studio](https://aistudio.google.com/)

### 1. Get the Project
If you downloaded a ZIP from GitHub, extract it and open a terminal inside the folder. If using git:
```bash
git clone https://github.com/Mask13/CFAM.git
cd CFAM
```

### 2. Set Up the Python Backend
Create a virtual environment (recommended) and install dependencies:
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Your Gemini API Key (`.env`)
Copy [`.env.example`](.env.example) to `.env`:
```bash
cp .env.example .env             # Windows: copy .env.example .env
```
Open `.env` and fill in your key:
```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-4-hydrogen
GEMINI_THINKING_LEVEL=low
GEMINI_MAX_OUTPUT_TOKENS=1024
GEMINI_MAX_HISTORY_MESSAGES=24
```
- `GEMINI_MODEL`: defaults to `gemini-4-hydrogen` (fast and efficient). You can switch to `gemini-3.5-flash-lite` (lowest cost) or `gemini-helium`.
- `GEMINI_THINKING_LEVEL`: `low` (or `minimal` with `gemini-3.5-flash-lite`) keeps credit usage down.
- Alternatively, you can leave `GEMINI_API_KEY` blank in `.env` and paste your key into the **key icon** inside the app (stored in memory for the current session only).
- **Never commit `.env`** — it is already listed in [`.gitignore`](.gitignore).

### 4. Install Frontend Dependencies
```bash
cd ui
npm install
cd ..
```

> **Note:** The parsed Humblewood data (`data/humblewood/`) and rendered visual assets (`ui/public/humblewood/`) are already included in the repository. Only re-run the ingestion script if you want to regenerate them from your own `HumblewoodMaster-V1.04` archive:
> ```bash
> python scripts/ingest_humblewood.py --source /path/to/HumblewoodMaster-V1.04
> ```

---

## Running the App

You need **two terminals** running at the same time (one for the backend API, one for the web UI).

**Terminal 1 — FastAPI Backend** (from the repo root, with `.venv` active):
```bash
python app/run_server.py
```
- API server: `http://localhost:8000`
- Interactive API docs (Swagger): `http://localhost:8000/docs`

**Terminal 2 — React / Vite Frontend:**
```bash
cd ui
npm start
```
- Open **`http://localhost:3000`** in your browser.

---

## How to Use the App

When the app opens, you'll see the **Battlemap Canvas** in the center, the collapsible **Character Sheet** on the left, the **Event Queue** on the right, and the **Humblewood Gemini DM** drawer docked beside it.

### 1. Configure the DM Panel
- **Model Selector:** Switch anytime between `Gemini 4 Hydrogen`, `Gemini 3.5 Flash-Lite` (lowest cost), and `Gemini Helium`.
- **API Key (optional):** If `.env` isn't set, click the **key icon** in the top-right of the DM drawer to enter your Gemini API key for the session.
- **Token Counter:** The `Tokens: X` chip tracks cumulative prompt + output token usage for the session.

### 2. Start a Humblewood Campaign
In the **DM Chat** tab:
1. Enter your **Hero** name (default `Pip`).
2. Choose one of the **10 Humblewood races** (Corvum, Gallus, Luma, Raptor, Strig, Cervan, Hedge, Jerbeen, Mapach, Vulpin).
3. Choose a **Class** (Fighter, Ranger, Rogue, Cleric, Bard, Wizard, Barbarian, Druid).
4. Click **Start Part 1: Meadowfen** to create your hero on the battlemap and start the session (if your API key is configured, Gemini gives an opening narration grounded in the adventure module).

### 3. Play in the DM Chat
- Type free-form actions (e.g., *"I talk to the shopkeeper about the forest fires"* or *"I stealth toward the bandit camp"*) or click quick-action chips (**Look around**, **Check party status**, **Roll Perception**).
- The DM automatically calls the Python 5e rules engine instead of inventing stats or rolls. Click the **`N tool call(s)`** chip under any DM message to inspect the exact dice rolls, skill checks, saving throws, attacks, lore lookups, or creatures spawned.
- **Active Scene Preview:** The thumbnail at the top of the chat shows the current map, battlemap, or animated spell GIF. Click it to open a full-screen view.

### 4. Browse Visuals & Spawn Creatures
Switch to the **Visuals & Spawn** tab inside the DM drawer:
- **Spawn Humblewood Creature / NPC:** Pick any of the **13 Bestiary monsters** (e.g., `Ashsnake`, `Aspect of Fire`, `Emberbat`) or **33 NPCs** (e.g., `Birdfolk Guard`, `Cervan Bandit General`), set `X` / `Y` coordinates, and click **Spawn on Map** to add it straight to the live battlemap.
- **Visual Gallery:** Browse and full-screen preview all **4 Region/City Maps**, **7 Battlemaps**, and **10 Animated Spell GIFs**.

### 5. Use the Tabletop Panels
- **Battlemap Canvas (center):** Pan/inspect the isometric grid, select tokens, move entities, and trigger combat.
- **Character Sheet (left):** Toggle open to view ability scores, AC, HP, equipment, skills, saving throws, and active conditions for the selected entity.
- **Event Queue (right):** Collapse or expand to inspect the underlying engine event log and filter events by entity.

---

## Running Tests & Building

```bash
# Backend & ingestion tests (from repo root)
pytest -v

# Frontend production build check
cd ui
npm run build
```

## Troubleshooting

- **"DM API unreachable" in the UI:** Make sure Terminal 1 (`python app/run_server.py`) is running on `http://localhost:8000`.
- **"GEMINI_API_KEY is not configured":** Add your key to `.env` and restart the backend, or paste it into the key icon inside the DM drawer.
- **Port already in use:** Stop any existing process on port `8000` (backend) or `3000` (frontend) before starting again.

---

# D&D 5e Game Engine Architecture Guide (from `furlat/dnd_engine`)

## 1. Core Architecture Overview

This D&D 5e game engine is built on a sophisticated event-driven architecture with component-based entities. The system models D&D mechanics through several interacting subsystems:

- **Registry System**: UUID-based global object registry for all game objects
- **Entity-Component Framework**: Entities composed of specialized component "blocks"
- **Value System**: Modifiable values with multiple modification sources
- **Event System**: Event-driven architecture for game state changes
- **Condition System**: Effects that modify entities through subconditions
- **Action Framework**: Structured approach to character actions

The fundamental principle is that **all game state changes flow through events**, allowing for interception, modification, and reaction at every stage.

## 2. Registry System

All game objects are globally accessible through a UUID-based registry system.

### Key Concepts:

- Every game object has a unique UUID that serves as its global identifier
- Objects register themselves in class-level registries upon creation
- Any object can be retrieved from anywhere using its UUID
- This enables decoupled communication between components

### Implementation Pattern:

```python
class BaseObject(BaseModel):
    uuid: UUID = Field(default_factory=uuid4)
    _registry: ClassVar[Dict[UUID, 'BaseObject']] = {}
    
    def __init__(self, **data):
        super().__init__(**data)
        self.__class__._registry[self.uuid] = self
        
    @classmethod
    def get(cls, uuid: UUID) -> Optional['BaseObject']:
        return cls._registry.get(uuid)
```

This pattern enables any object to look up any other object without direct references, which is foundational for the event system.

## 3. Value System

The value system is the foundation for all game mechanics.

### 3.1 ModifiableValue

`ModifiableValue` is the core building block that represents any value that can be modified (ability scores, AC, saving throws, etc.).

Key features:
- Base value that can be modified through different channels
- Multiple modification sources with different priorities
- Support for special statuses (advantage, critical, auto-hit)
- Propagation of effects between entities

### 3.2 Modification Channels

Each value has four channels for modifications:

1. **self_static**: Direct modifiers applied to the value
2. **self_contextual**: Context-dependent modifiers based on situation
3. **to_target_static**: Outgoing modifiers applied to others
4. **to_target_contextual**: Outgoing situational modifiers

```
ModifiableValue
├── self_static         (always applies to self)
├── self_contextual     (applies to self based on context)
├── to_target_static    (always applies to targets)
└── to_target_contextual (applies to targets based on context)
```

### 3.3 Modifier Types

The system supports different types of modifiers:

- **NumericalModifier**: Changes a value by addition
- **AdvantageModifier**: Applies advantage or disadvantage
- **CriticalModifier**: Modifies critical hit chances
- **AutoHitModifier**: Forces automatic hits or misses
- **ResistanceModifier**: Changes damage resistances/vulnerabilities

### 3.4 Cross-Entity Propagation

Values can interact across entities using `set_from_target()` and `reset_from_target()`:

```python
# During an attack
target_ac.set_from_target(attacker_bonus)  # AC affected by attacker's abilities
attacker_bonus.set_from_target(target_ac)  # Attack roll affected by target's defenses
```

## 4. Entity-Component Framework

Entities are composed of specialized component "blocks" that provide different functionality.

### 4.1 BaseBlock

All blocks inherit from `BaseBlock`, which provides:
- Registry integration
- Value management
- Target propagation
- Context handling

### 4.2 Entity Structure

```
Entity
├── ability_scores    (STR, DEX, CON, INT, WIS, CHA)
├── skill_set         (Perception, Stealth, etc.)
├── saving_throws     (Saving throw capabilities)
├── health            (HP, damage handling)
├── equipment         (Weapons, armor, items)
├── action_economy    (Actions, bonus actions, reactions)
├── senses            (Position, vision, awareness)
└── active_conditions (Current effects on entity)
```

### 4.3 Component Interaction

Components interact through:
1. Direct method calls when immediate response is needed
2. Event system for reactions and interrupts
3. Value cross-propagation for mutual effects

### 4.4 Specialized Components

Each component specializes in one aspect of game mechanics:
- **AbilityScores**: Base attributes and modifiers
- **SkillSet**: Skill proficiencies and bonuses
- **Health**: Damage tracking and resistances
- **Equipment**: Weapons, armor, and item effects
- **ActionEconomy**: Action resource management

## 5. Event System

The event system is the nervous system of the game engine, enabling decoupled communication between components.

### 5.1 Events

Events are self-contained objects that represent something happening in the game:

```python
class Event(BaseObject):
    name: str
    event_type: EventType  # ATTACK, MOVEMENT, DAMAGE, etc.
    phase: EventPhase      # DECLARATION, EXECUTION, EFFECT, COMPLETION
    source_entity_uuid: UUID
    target_entity_uuid: Optional[UUID]
    parent_event: Optional[UUID]
    # Event-specific data...
```

### 5.2 Event Lifecycle

Events progress through phases:
1. **DECLARATION**: Initial intent (e.g., "I want to attack")
2. **EXECUTION**: Action execution (e.g., rolling dice)
3. **EFFECT**: Applying effects (e.g., dealing damage)
4. **COMPLETION**: Finalizing (e.g., updating state)

```
DECLARATION → EXECUTION → EFFECT → COMPLETION
```

Events transition using `phase_to()`, which creates a new event with updated phase and data:

```python
def phase_to(self, new_phase: EventPhase, **kwargs) -> 'Event':
    updated_data = self.model_dump()
    updated_data.update(kwargs)
    updated_data["phase"] = new_phase
    updated_data["modified"] = True
    return self.__class__(**updated_data)
```

### 5.3 Event Handlers

Event handlers respond to specific event patterns:

```python
class EventHandler(BaseObject):
    trigger_conditions: List[Trigger]
    handler_function: EventProcessor
    entity_uuid: UUID
```

### 5.4 Triggers

Triggers define when handlers activate:

```python
class Trigger:
    event_types: List[EventType]
    phases: List[EventPhase]
    source_entity_uuids: Optional[List[UUID]]
    target_entity_uuids: Optional[List[UUID]]
    # Other conditions...
```

### 5.5 Handler Registration

Handlers are registered with entities:

```python
def add_event_handler(self, event_handler: EventHandler) -> None:
    self.event_handlers[event_handler.uuid] = event_handler
    for trigger in event_handler.trigger_conditions:
        self.event_handlers_by_trigger[trigger].append(event_handler)
```

## 6. Condition System

Conditions are effects applied to entities (like Blinded, Charmed, Raging).

### 6.1 Condition Hierarchy

The key insight is that conditions use a **parent-child hierarchy**:

```
BaseCondition (parent)
└── SubConditions (children)
```

The parent condition:
- Manages the overall effect lifecycle
- Registers event handlers
- Tracks subconditions

The subconditions:
- Apply actual modifiers to the entity
- Are removed when the parent is removed
- Can be added/removed dynamically

### 6.2 Condition Registration

Conditions must be registered with their parent:

```python
def _apply(self, event: Event) -> Tuple[List[Tuple[UUID,UUID]],List[UUID],List[UUID],Optional[Event]]:
    # Returns:
    # - List of (block_uuid, modifier_uuid) tuples
    # - List of event handler UUIDs
    # - List of subcondition UUIDs
    # - Modified event
```

### 6.3 Condition-Event Interaction Pattern

This is the critical pattern for dynamic condition behavior:

1. **Parent condition** sets up event handlers during application
2. **Event handlers** create events that trigger application/removal of subconditions
3. **Subconditions** apply the actual modifiers to the entity

Example flow:

```
1. AdaptiveArmorCondition applies
   └── Sets up "damage taken" event handler
   └── Creates AdaptiveArmorBaseCondition (basic AC bonus)

2. Entity takes fire damage
   └── Event handler triggers
   └── Creates a "apply resistance" event

3. "Apply resistance" event
   └── Removes old resistance subcondition (if any)
   └── Creates FireResistanceCondition subcondition
```

### 6.4. Condition Removal Cascade

When a parent condition is removed:
1. It removes all registered subconditions
2. It removes all registered event handlers
3. Each subcondition removes its modifiers

This ensures clean cleanup and prevents dangling effects.

### 6.5 Condition State Management

**CRITICAL POINT**: Conditions themselves should be immutable after application. Any state changes must happen through the creation/removal of subconditions.

❌ WRONG:
```python
def event_handler(event, entity_uuid):
    condition.some_value += 1  # WRONG! Directly modifying condition state
```

✅ CORRECT:
```python
def event_handler(event, entity_uuid):
    # Create an event that will create/remove subconditions
    new_event = Event(...)
    subcondition = SomeSubcondition(...)
    subcondition.apply(new_event)
```

### 6.6 Event Handler State Pattern

When event handlers need to maintain state between calls, use the `partial` function:

```python
from functools import partial

# During condition application
image_iterator = cycle(subcondition_uuids)
handler = EventHandler(
    handler_function=partial(self.handle_missed_attack, image_iterator)
)
```

This ensures the state is tied to the specific event handler instance.

## 7. Action Framework

Actions represent complex player/monster abilities.

### 7.1 Action Structure

```python
class Action(BaseObject):
    name: str
    description: str
    prerequisites: OrderedDict[str, EventProcessor]  # Checks before action
    consequences: OrderedDict[str, EventProcessor]   # Effects of action
    cost_type: CostType  # actions, bonus_actions, reactions, movement
    cost: int
```

### 7.2 Action Flow

1. **Declaration**: Create an event declaring intent
2. **Prerequisites**: Check if action can be performed
3. **Consequences**: Apply effects in order
4. **Revalidation**: Check prerequisites again after each consequence (optional)

```python
def apply(self, parent_event: Optional[Event] = None) -> Optional[Event]:
    # 1. Declare action
    event = self.create_declaration_event(parent_event)
    
    # 2. Check prerequisites
    if event.canceled:
        return event
    event = self.check_prerequisites(event)
    
    # 3. Apply consequences if prerequisites met
    if event.canceled:
        return event
    return self.apply_consequences(event)
```

### 7.3 Action Phases

Actions automatically handle event phases:

```python
def apply_consequences(self, event: Event) -> Optional[Event]:
    # Move to EXECUTION phase
    event = event.phase_to(EventPhase.EXECUTION)
    
    # Apply each consequence in sequence
    for consequence_name, consequence_func in self.consequences.items():
        event = consequence_func(event, event.source_entity_uuid)
        if event.canceled:
            return event
        
        # Optional revalidation of prerequisites
        if self.revalidate_prerequisites:
            event = self.check_prerequisites(event)
            if event.canceled:
                return event
    
    # Move to COMPLETION phase
    return event.phase_to(EventPhase.COMPLETION)
```

## 8. System Integration

Understanding how these systems work together is key to creating complex interactions.

### 8.1 The Complete Flow

A typical game action flows through the system like this:

```
Action
  └── Creates Declaration Event
      └── Triggers Event Handlers
          └── May Create/Modify Conditions
              └── Apply Modifiers to Values
                  └── Affect Dice Rolls/Outcomes
                      └── Determine Action Results
                          └── Apply Effects
                              └── Trigger More Events
```

### 8.2 Common Patterns

#### Pattern 1: Dynamic Condition Response

```
Parent Condition
├── Creates Event Handlers (on apply)
└── Handlers Create/Remove Subconditions (on events)
    └── Subconditions Apply/Remove Modifiers (on apply/remove)
```

Example: Adaptive Armor responding to damage types

#### Pattern 2: Stacking Bonuses

```
Parent Condition
├── Creates Event Handlers (on apply)
│   └── Handlers Track Progress/State
│       └── Create New Subconditions with Greater Effect
└── Subconditions Apply Bonuses Based on Level (on apply)
```

Example: Battle trance improving with successive hits

#### Pattern 3: Triggered Effects

```
Parent Condition
├── Applies Base Effect (on apply)
└── Creates Event Handlers (on apply)
    └── Handlers Trigger Special Effect Subconditions (on events)
        └── Effect Subconditions Apply Short-term Modifiers (on apply)
```

Example: Counterspelling a spell being cast

### 8.3 Implementation Guidelines

1. **Separation of Concerns**
   - Parent conditions handle lifecycle and event registration
   - Subconditions handle actual modification application
   - Event handlers coordinate subcondition creation/removal

2. **Clean Removal**
   - All effects must be removable
   - Register all event handlers and subconditions
   - Use UUIDs rather than direct references

3. **State Management**
   - Never modify condition state after application
   - Use subconditions to represent state changes
   - Use `partial` for handlers that need to maintain state

4. **Event Propagation**
   - Respect event phase progression
   - Create new events rather than modifying existing ones
   - Use event hierarchies (parent/child) for related effects

## 9. Advanced Techniques

### 9.1 Complex Condition Interactions

For conditions that interact with each other (like invisibility ending when attacking):

1. Create a parent condition with subcondition for the effect
2. Add event handlers that monitor for triggering events
3. Have handlers remove the parent condition directly

```python
class InvisibilitySpell(BaseCondition):
    def _apply(self, event):
        # Create invisibility effect subcondition
        invisible = InvisibleCondition(...)
        invisible.apply(event)
        sub_conditions_uuids.append(invisible.uuid)
        
        # Add event handler to end invisibility on attack
        end_handler = EventHandler(
            trigger_conditions=[
                Trigger(event_types=[EventType.ATTACK], 
                        phases=[EventPhase.DECLARATION],
                        source_entity_uuids=[self.target_entity_uuid])
            ],
            handler_function=self.end_invisibility
        )
        # ... register handler
```

### 9.2 Conditional Modifiers

For modifiers that only apply in certain situations:

1. Use contextual modifier channels
2. Define functions that determine when modifier applies
3. Pass these functions to the modifier registration

```python
# Create a conditional modifier function
def only_against_dragons(source_uuid, target_uuid, context):
    target = Entity.get(target_uuid)
    if "dragon" in target.type.lower():
        return NumericalModifier(name="Dragon Slayer", value=3)
    return None

# Register with contextual channel
weapon.damage_bonus.self_contextual.add_value_modifier(
    ContextualNumericalModifier(callable=only_against_dragons)
)
```

### 9.3 Temporary Effects

For effects that should last for one attack or action:

1. Create a subcondition with specific duration
2. Use an event handler to clean up after the event completes
3. Possibly use `DurationType.ON_CONDITION` for automatic cleanup

```python
# Create temporary condition
temp_effect = TemporaryBoostCondition(
    duration=Duration(
        duration=1,
        duration_type=DurationType.ON_CONDITION
    )
)
temp_effect.apply(event)

# Add cleanup handler
cleanup_handler = EventHandler(
    trigger_conditions=[
        Trigger(
            event_types=[EventType.ATTACK],
            phases=[EventPhase.COMPLETION],
            specific_event_uuid=event.uuid  # Only this specific event
        )
    ],
    handler_function=lambda e, uuid: entity.remove_condition(temp_effect.name)
)
```

## 10. Summary

The power of this architecture comes from the elegant way these systems interact:

1. **Registry System** provides global object access
2. **Value System** enables complex modification paths
3. **Entity-Component Framework** organizes functionality
4. **Event System** enables reactions and interactions
5. **Condition System** allows complex, layered effects
6. **Action Framework** structures player/monster abilities

Remember these key principles:

1. All game state changes flow through events
2. Conditions manage effects through subconditions
3. Event handlers orchestrate condition changes
4. Modifiers affect values, not conditions directly
5. Clean registration ensures proper cleanup

By mastering these patterns, you can create arbitrarily complex game mechanics that accurately model D&D's rich interactions.

## Testing on Android (Termux)

You can run the DM directly on an Android phone with no PC using **Termux** (install from [F-Droid](https://f-droid.org/packages/com.termux/), not the outdated Play Store build):

```bash
pkg update -y && pkg install -y git
git clone https://github.com/Mask13/CFAM.git
cd CFAM
bash start_termux.sh
```

- Uses `requirements-mobile.txt` (skips `pymupdf`, `pillow`, and `piper-tts` so installs are lighter on Android). Voice narration falls back to your phone browser's built-in speech.
- Builds `ui/dist` once and serves **both** the UI and API from `http://localhost:8000` (single process).
- On a small screen, the DM drawer expands to full width automatically.
- To let another device on the same Wi‑Fi connect, run `HOST=0.0.0.0 bash start_termux.sh` (or set `HOST=0.0.0.0` on Windows/PC).


## Campaign journal (long-term memory)

On top of the last 24 chat messages, the app keeps a rolling **bullet-point markdown journal** (party, companions, story so far, NPCs, locations, open threads, inventory, promises/secrets). Every 4 turns a cheap model (`JOURNAL_MODEL`, default `gemini-3.5-flash-lite`; `JOURNAL_EVERY_TURNS` to change) folds the new events into it, and the DM re-reads it at the start of a session (new chat or loaded save) and then every 15 player turns (`JOURNAL_READ_EVERY_TURNS`), instead of on every message, to save tokens. 

- View, edit, or force an update in the **Journal** tab. Your edits become the new baseline.
- It is stored in campaign saves and also written to `data/journals/<session>.md`.
- Every chat turn is autosaved as a save named **autosave**, so after restarting the app just Load it to resume with the journal intact.


## Saving and loading campaigns

Click the **Save** icon in the DM chat header to name and save your campaign, or load/delete an earlier one. A save captures the transcript, current location and scene, your hero, companions (with their memories and attitude), and every creature on the battlemap with its current HP. Saves are JSON files in `data/saves/` (git-ignored). After loading, the DM continues from the last ~24 messages of the story.


## NPC companions

Open the **Party** tab in the DM drawer to recruit up to 3 companions:

| Companion | Source stat block | Role |
|---|---|---|
| Havel of the Autumn Moon | Havel (canon, Part 3) | Tender / healer |
| Tevor of the Spring Path | Tevor (canon, Part 3) | Nervous young Tender |
| Dame Ysolde Thornwick* | Strig Knight | Frontline protector |
| Quill Brindlefoot* | Jerbeen Swashbuckler | Skirmisher / scout |
| Marrow Fiddlewick* | Hedge Bard | Bard / morale |

\* Original campaign characters built on official Humblewood stat blocks.

- Recruiting spawns the companion on the battlemap with the real stat block.
- The DM (one Gemini call, no extra cost) voices them as `[Name]: "..."` lines, plays their combat turns with the dice tools, and records memories/attitude through an `update_companion` tool, so they remember the story.
- With narration on, each companion speaks in their own local Piper voice.
- Edit or add companions in `data/humblewood/companions.json`.


## Voice narration (local, offline)

The DM's replies can be read aloud by a local [Piper](https://github.com/OHF-Voice/piper1-gpl) voice running on the machine hosting the app (no cloud TTS, no extra API cost).

- Click the speaker icon under any DM message to hear it, or toggle the **Record Voice** icon in the chat header to auto-narrate every reply.
- The first time you speak, the voice model (~60 MB) is downloaded to `data/voices/`; after that it works fully offline.
- Change the voice with `TTS_VOICE` in `.env` (`en_GB-alan-medium` default, `en_GB-alba-medium`, `en_US-ryan-medium`, `en_US-amy-medium`).
- If Piper isn't installed, the app falls back to your browser's built-in voice. Install with `pip install piper-tts` (already in `requirements.txt`).

