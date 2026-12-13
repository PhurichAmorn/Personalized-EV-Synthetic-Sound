"""Typed desktop commands over the existing Qt-backed application state."""

import math
from audio import SOUND_RECIPES
from experiment.best_guess import GuessBlocks
from backend.native_audio import NativeAudio
from experiment.source_history import SourceHistory
from experiment.evaluation import Evaluation


class DesktopBridge:
    def __init__(self, controller):
        self.controller = controller
        # One search since 2026-11-30: Best guess (experiment/best_guess.py) with the blind evaluation. Building blocks and the older searches
        # are in experiment/legacy/ (benchmarks only); 'blocks-guess' stays the search name in the start command.
        self.searches = {'blocks-guess': GuessBlocks()}
        self.source_discovery = self.searches['blocks-guess']
        self.history = SourceHistory(self.source_discovery)
        self.native_audio = NativeAudio(controller)
        self.evaluation = Evaluation(self.history)  # blind baseline-vs-final rating after a session

    def snapshot(self):
        c = self.controller
        s = c.search
        return {
            'sourceDiscovery': self.source_discovery.snapshot(),
            'historyPreview': self.history.preview,
            'mySound': self.history.my_sound, 'mySounds': self.history.my_sounds,
            'sourceMode': c.sourceMode, 'beamngConnected': c.beamngConnected,
            'beamngError': c.beamngError, 'beamngThrottle': c.telemetryThrottle,
            'beamngBrake': c.telemetryBrake, 'beamngRegen': c.telemetryRegen,
            'running': c.running, 'starting': c.sound_starting,
            'speed': c.speed, 'rpm': c.rpm, 'gear': c.gear, 'hasGears': c.hasGears,
            'maxRpm': c.maxRpm, 'speedGaugeMaximum': c.speedGaugeMaximum, 'kmhPerOctave': c.kmhPerOctave,
            'power': c.power, 'charge': c.charge, 'regenActive': c.regenActive,
            'acceleration': c.beamng_acceleration if c.sourceMode == 'BeamNG' else c.car.acceleration_m_s2,
            'motorLoad': c._signed_motor_load(), 'sourceAudition': c.source_audition,
            'vehicle': c.selectedVehicle, 'vehicleNames': c.vehicleNames,
            'specs': c.specs,
            'soundTheme': c.selectedSoundTheme, 'soundThemes': c.soundThemes,
            'soundRecipes': {mode: list(recipes) for mode, recipes in SOUND_RECIPES.items()},
            'soundRecipeSelection': c.sound_recipe.copy(),
            'parameters': c.parameters, 'soundSweepActive': c.soundSweepActive,
            'audioError': c.error, 'throttleInput': c.throttleInput, 'controllerThrottle': c.controller_pedals()[0], 'controllerBrake': c.controller_pedals()[1],
            'brakeInput': c.brakeInput, 'controllerName': c.controllerName,
            'controllerBattery': c.controllerBattery, 'controllerError': c.controllerError,
            'availableControllers': c.availableControllers,
            'controllerEnabled': c.controllerEnabled,
            'search': {
                'active': s.active, 'participant': s.participant, 'mode': s.mode,
                'learningMethod': s.learningMethod, 'algorithm': s.data.get('algorithm', '') if s.data else '',
                'pairNumber': s.pairNumber,
                'selected': s.selected, 'triedA': s.triedA, 'triedB': s.triedB,
                'preference': s.preference, 'preferenceReady': s.preferenceReady,
                'ratingA': s.ratingA, 'ratingB': s.ratingB,
                'ratingSources': s.ratingSources, 'feedbackReady': s.feedbackReady,
                'checkpoint': s.checkpoint, 'error': s.error,
                'stage': ('Explore recipes' if s.pairNumber <= 4 else 'Tune linked traits' if s.pairNumber <= 14
                          else 'Combine preferred traits' if s.pairNumber <= 18 else 'Refine')
                         if s.data and s.data.get('algorithm') == 'recipe-pairwise-v1' else
                         # v2 phases follow LiveSearch._prepare_probe_pair: probes, tune, combine, branch challenge, refine.
                         ('Explore recipes' if s.pairNumber <= 4 else 'Tune linked traits' if s.pairNumber <= 14
                          else 'Combine preferred traits' if s.pairNumber <= 17 else 'Challenge current best'
                          if s.pairNumber == 18 else 'Refine')
                         if s.data and s.data.get('algorithm') == 'recipe-pairwise-v2' else '',
                'pairRecipes': {slot: s.data['candidates'][ident].get('recipe_name', '')
                                for slot, ident in s.data.get('pair', {}).items()} if s.data else {},
            },
        }

    @staticmethod
    def _number(payload, key):
        value = payload.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f'Invalid {key} pedal value')
        return float(value)

    def _block_options(self):
        """Choices of the Sound Lab block builder: the session's own block vocabulary (experiment/sound_blocks.py)."""
        from experiment import sound_blocks as sb
        return {'bodies': list(sb.BODIES), 'tops': list(sb.TOPS), 'partners': {k: list(v) for k, v in sb.PARTNERS.items()}, 'levels': list(sb.TOP_LEVELS),
                'pitches': sb.PITCHES, 'buzz': list(sb.BUZZ_STEPS), 'brightness': list(sb.BRIGHT_GRID), 'names': sb.NAMES,
                'default': {**sb.DEFAULT, 'brightness': sb.BRIGHT_GRID[2]}, 'synthTops': ['synth', 'bell']}  # only what a session can reach: buzz off/strong, 5 brightness steps

    def _block_summary(self):
        """How many sounds the Sound Lab can build and the session can reach (experiment/sound_blocks.py summary); counted once, about a second."""
        from experiment import sound_blocks as sb
        if not hasattr(self, '_block_summary_cache'):
            table = sb.load_table()
            self._block_summary_cache = sb.summary(table) if table else {'error': 'No safe-area table yet (tools/sound_map/block_sweep.py), so the count is not available.'}
        return self._block_summary_cache

    @staticmethod
    def _block_brightness(table, sound):
        """The brightness steps at which this block sound passes the drive check (the same rule as _recipe)."""
        from experiment import sound_blocks as sb
        if not table: return list(sb.BRIGHT_GRID)
        if sound['partner'] not in sb.PARTNERS.get(sound['top'], ()): sound = {**sound, 'partner': None}
        entry = sb.nearest_entry(table, sound)
        return [b for b in sb.BRIGHT_GRID if sb.safe(entry, sb.cutoff_for(entry, b))]

    def _block_available(self, table, sound):
        """Per block, the options that work with the other chosen blocks; Sound Lab greys out the rest. An option works if any brightness
        passes, because the brightness then shifts to the nearest one that does."""
        from experiment import sound_blocks as sb
        options = {'body': list(sb.BODIES), 'top': list(sb.TOPS), 'partner': [None, *sb.PARTNERS.get(sound['top'], ())], 'level': list(sb.TOP_LEVELS),
                   'pitch': list(range(len(sb.PITCHES))), 'buzz': list(sb.BUZZ_STEPS), 'chord': list(sb.CHORDS), 'bell': [False, True], 'vowel': [False, True]}
        return {'brightness': self._block_brightness(table, sound),
                **{field: [v for v in values if self._block_brightness(table, {**sound, field: v})] for field, values in options.items()}}

    def _block_build(self, payload):
        """One block sound -> the live recipe the session would play (same _recipe: safe-area table, brightness to low-pass, loudness gain), or an error."""
        from experiment import sound_blocks as sb
        sound = sb.full({k: v for k, v in (payload.get('blocks') or {}).items() if k in sb.DEFAULT})
        motion = payload.get('motion') if payload.get('motion') in ('rise', 'evolving') else 'rise'
        if sound['body'] not in sb.BODIES or sound['top'] not in sb.TOPS or sound['level'] not in sb.TOP_LEVELS or not 0 <= int(sound['pitch']) < len(sb.PITCHES):raise ValueError('Unknown block')
        if sound['partner'] and sound['partner'] not in sb.PARTNERS.get(sound['top'], ()):sound['partner'] = None
        g = self.searches['blocks-guess']
        if g.table is None: g.table = sb.load_table(g.table_path)  # the session loads it at start; Sound Lab needs it before any session
        available = self._block_available(g.table, sound); target = sound['brightness']
        recipe = g._recipe(sound, motion)
        if not recipe and available['brightness']:  # only the brightness fails: shift to the nearest one that passes
            target = min(available['brightness'], key=lambda b: abs(b - target))
            recipe = g._recipe({**sound, 'brightness': target}, motion)
        if recipe: return {'recipe': recipe, 'brightness': target, 'available': available}
        entry = sb.nearest_entry(g.table, sound)  # blocked: its layers are sent for the diagram only, without a recipe, so it cannot be played
        stack = sb.build(sound, sb.cutoff_for(entry, sound['brightness']))[0]['stack']
        return {'stack': stack, 'available': available, 'error': 'This combination fails the safe-area drive check at every brightness, so a session would never play it. Change a block.'}

    @staticmethod
    def _text(payload, key):
        value = payload.get(key)
        if not isinstance(value, str):
            raise ValueError(f'Invalid {key}')
        return value

    @staticmethod
    def _bool(payload, key):
        value = payload.get(key)
        if not isinstance(value, bool):
            raise ValueError(f'Invalid {key}')
        return value

    def command(self, name, payload):
        if not isinstance(payload, dict):
            raise ValueError('Invalid payload')
        c, s = self.controller, self.controller.search
        if name.startswith('sourceDiscovery'):
            discovery = self.source_discovery
            if name == 'sourceDiscoveryStart':
                if s.active or c.soundSweepActive:raise ValueError('Stop the native experiment or debug sweep first')
                if discovery.active:raise ValueError('Finish the current source trial before starting another')
                search = payload.get('search', 'blocks-guess')
                if search not in self.searches:raise ValueError('Unknown search')
                discovery = self.source_discovery = self.history.discovery = self.searches[search]
                discovery.start(payload.get('motion'));self.history.begin(bool(payload.get('participant')),c.selectedVehicle,c.source_mode)
            elif name == 'sourceDiscoveryPlayed':discovery.played(self._text(payload,'id'))
            elif name == 'sourceDiscoveryHeard':discovery.heard(self._text(payload,'id'),payload.get('context',{}))
            elif name == 'sourceDiscoveryFeedback':discovery.feedback(payload.get('ratings'),payload.get('context',{}),payload.get('choice'))
            elif name == 'sourceDiscoveryPlayoff':discovery.playoff_feedback(payload.get('choice'),payload.get('context',{}))
            elif name == 'sourceDiscoveryFinish':discovery.finish(payload.get('id'))
            elif name == 'sourceDiscoveryEnd':discovery.end()
            elif name == 'sourceDiscoveryRate':discovery.rate(payload.get('rating'),payload.get('comment',''))
            elif name == 'sourceDiscoverySkip':discovery.skip_similar(payload.get('ids'))
            elif name == 'sourceDiscoveryExport':return discovery.export()
            elif name == 'sourceDiscoveryRetry':
                if discovery.busy or not discovery.active:raise ValueError('No failed active trial to retry')
                with discovery.lock:discovery._prepare()
            else:raise ValueError('Unknown source discovery command')
            if name in ('sourceDiscoveryFeedback','sourceDiscoveryPlayoff','sourceDiscoveryFinish','sourceDiscoveryEnd','sourceDiscoveryRate'):self.history.save()  # autosave to local history
            return self.snapshot()
        if name.startswith('evaluation'):
            if self.source_discovery.active:raise ValueError('Finish the session before the evaluation')
            if name == 'evaluationStart':return self.evaluation.start(payload.get('id') and self._text(payload,'id'))
            if name == 'evaluationRate':return self.evaluation.rate(payload.get('ratings'))
            if name == 'evaluationPlayed':return self.evaluation.played(payload.get('letter'))
            if name == 'evaluationCancel':return self.evaluation.cancel()
            raise ValueError('Unknown evaluation command')
        if name == 'blockOptions':return self._block_options()
        if name == 'blockBuild':return self._block_build(payload)
        if name == 'blockSummary':return self._block_summary()
        if name == 'historyList':return self.history.listing()
        if name == 'historyGet':return self.history.get(self._text(payload,'id'))
        if name == 'historyStar':return self.history.star(self._text(payload,'id'),self._bool(payload,'value'))
        if name == 'historyMeta':
            flag, note = payload.get('participant'), payload.get('note')
            if flag is not None and not isinstance(flag, bool) or note is not None and not isinstance(note, str):raise ValueError('Invalid history field')
            return self.history.set_meta(self._text(payload,'id'),flag,note)
        if name == 'mySound':self.history.choose(self._text(payload,'id'));return self.snapshot()
        if name == 'historyDelete':return self.history.delete(self._text(payload,'id'))
        if name == 'historyPreview':self.history.render(self._text(payload,'id'),self._text(payload,'candidate'));return self.snapshot()
        if name.startswith('native'):return self.native_audio.command(name, payload)
        if name == 'historyPreviewClear':self.history.clear();return self.snapshot()
        if self.source_discovery.active and name in ('searchStart','searchRestore','tracePreview','sweep'):
            raise ValueError('Finish the source-discovery trial before native search or audio debugging')
        if name == 'vehicleStart':
            if not c.running:c.toggle()
            return {'running': c.running, 'starting': c.sound_starting}
        elif name == 'sourceMode':
            c.selectSource(self._text(payload, 'value'))
        elif name == 'toggle':
            c.toggle()
        elif name == 'sourceAudition':
            enabled = self._bool(payload, 'value')
            if enabled and (s.active or c.soundSweepActive):
                raise ValueError('Stop the active experiment or audio debug sweep before source audition')
            c.source_audition = enabled
            c._update_audio()
        elif name == 'vehicle':
            value = self._text(payload, 'name')
            if value not in c.vehicleNames:
                raise ValueError('Unknown vehicle')
            c.selectVehicle(value)
            if self.source_discovery.active:self.history.note_vehicle(value)
        elif name == 'theme':
            value = self._text(payload, 'name')
            if value not in c.soundThemes:
                raise ValueError('Unknown sound theme')
            c.selectSoundTheme(value)
        elif name == 'recipeCycle':
            value = self._text(payload, 'name')
            if value not in SOUND_RECIPES:
                raise ValueError('Unknown sound theme')
            c.cycleSoundRecipe(value)
        elif name == 'starting':
            c.setSoundStarting(self._bool(payload, 'value'))
            c._pedals_changed()
        elif name == 'pedals':
            throttle = self._number(payload, 'throttle')
            brake = self._number(payload, 'brake')
            c.external_throttle, c.external_brake = throttle, brake
            c._pedals_changed()
        elif name == 'powertrain':
            return c.powertrain
        elif name == 'focus':
            c.input_focused = self._bool(payload, 'value')
            if not c.input_focused:
                c.external_throttle = c.external_brake = 0.0
                c.gamepad_armed = False
            c._pedals_changed()
        elif name == 'controller':
            value = payload.get('id')
            if type(value) is not int:
                raise ValueError('Invalid controller id')
            c.selectController(value)
        elif name == 'controllerEnabled':
            c.setControllerEnabled(self._bool(payload, 'value'))
        elif name == 'sweep':
            c.toggleSoundSweep()
        elif name == 'debugVisible':
            c.enableSoundDebug(self._bool(payload, 'value'))
        elif name == 'soundDebug':
            return c.soundDebug()
        elif name == 'searchStart':
            if self.source_discovery.active:raise ValueError('Finish the source-discovery trial first')
            s.start(self._text(payload, 'participant'), self._text(payload, 'mode'),
                    self._text(payload, 'method'))
        elif name == 'searchSessions':
            return s.sessions(self._text(payload, 'participant'))
        elif name == 'searchRestore':
            s.restore(self._text(payload, 'id'), self._bool(payload, 'favoriteOnly'))
        elif name == 'searchChoose':
            slot = self._text(payload, 'slot')
            if slot not in ('A', 'B'):
                raise ValueError('Invalid sound slot')
            s.choose(slot)
        elif name == 'searchPreference':
            value = payload.get('value')
            if value not in ('A', 'equal', 'B'):
                raise ValueError('Invalid preference')
            s.ratePreference(value)
        elif name == 'searchRate':
            slot = self._text(payload, 'slot')
            value = payload.get('value')
            if slot not in ('A', 'B') or type(value) is not int or not 1 <= value <= 7:
                raise ValueError('Invalid sound rating')
            s.rate(slot, value)
        elif name == 'searchSimilar':
            s.retrySimilar()
        elif name == 'searchNeither':
            s.rejectBoth()
        elif name == 'searchNext':
            s.next()
        elif name == 'searchContinue':
            s.continueBlock()
        elif name == 'searchFinish':
            satisfied = self._bool(payload, 'satisfied')
            favorite_slot = payload.get('favoriteSlot', '')
            if favorite_slot not in ('', 'A', 'B') or (satisfied and favorite_slot not in ('A', 'B')):
                raise ValueError('Choose sound A or B to save')
            s.finish(satisfied, favorite_slot)
        elif name == 'searchDiscard':
            return s.discard()
        elif name == 'traceSessions':
            return s.traceSessions()
        elif name == 'traceSession':
            return s.traceSession(self._text(payload, 'id'))
        elif name == 'traceDelete':
            return s.deleteSession(self._text(payload, 'id'))
        elif name == 'tracePreview':
            return s.previewTraceCandidate(self._text(payload, 'sessionId'), self._text(payload, 'candidateId'))
        else:
            raise ValueError(f'Unknown command: {name}')
        return self.snapshot()
