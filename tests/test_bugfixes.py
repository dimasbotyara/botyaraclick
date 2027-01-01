"""
botyaraclick - tests/test_bugfixes.py
Регрессионные тесты для исправленных багов игровой логики и UI.

Запуск:
    python -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

_TEMP_CONFIG_DIR = tempfile.TemporaryDirectory(prefix="botyaraclick-fixes-")
os.environ["BOTYARACLICK_CONFIG_DIR"] = _TEMP_CONFIG_DIR.name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame

from core.save_manager import SaveManager
from core.event_system import ActiveEvent, EventSystem
from core.achievement_tracker import AchievementTracker
from locales.locale_manager import LocaleManager
from data.events import EVENTS
from data.themes import THEME_ORDER, get_theme


def setUpModule():
    pygame.init()
    pygame.display.set_mode((1280, 720))


def tearDownModule():
    pygame.quit()
    _TEMP_CONFIG_DIR.cleanup()


def _fresh_save():
    return SaveManager(config_dir=_TEMP_CONFIG_DIR.name,
                       migrate_legacy=False)


def _event_data(event_id):
    for ev in EVENTS:
        if ev["id"] == event_id:
            return ev
    raise KeyError(event_id)


class EventSystemTests(unittest.TestCase):
    """Баги начисления наград и учёта кликов ивентов."""

    def _state(self, save):
        return {
            "screen_width": 1280,
            "screen_height": 720,
            "current_era": 0,
            "money": 1000.0,
            "click_power": 5.0,
        }

    def test_challenge_success_on_timeout_gives_reward_once(self):
        """Успешный challenge по таймауту обязан начислить награду ровно 1 раз."""
        es = EventSystem()
        es._next_event_timer = 999
        save = _fresh_save()
        save.new_game(1)
        state = self._state(save)

        challenge_data = next(e for e in EVENTS if e["type"] == "challenge")
        ev = ActiveEvent(challenge_data, state)
        ev.challenge_clicks = ev.challenge_required
        es.active_events.append(ev)

        results = es.update(ev.time_left + 0.1, state)
        self.assertTrue(results)
        self.assertEqual(results[0]["type"], "challenge_complete")
        self.assertGreater(results[0]["reward"], 0)

        # На следующем кадре повторной награды быть не должно
        self.assertIsNone(es.update(0.1, state))

    def test_failed_challenge_and_missed_golden_reported(self):
        es = EventSystem()
        es._next_event_timer = 999
        save = _fresh_save()
        save.new_game(1)
        state = self._state(save)

        challenge_data = next(e for e in EVENTS if e["type"] == "challenge")
        ev = ActiveEvent(challenge_data, state)
        es.active_events.append(ev)

        results = es.update(ev.time_left + 0.1, state)
        self.assertEqual(results[0]["type"], "challenge_failed")

        golden_data = next(e for e in EVENTS if e["type"] == "golden")
        golden = ActiveEvent(golden_data, state)
        es.active_events.append(golden)
        results = es.update(golden.time_left + 0.1, state)
        self.assertEqual(results[0]["type"], "golden_missed")

    def test_survived_debuff_reported(self):
        """Пережитый дебафф фиксируется до удаления из active_buffs."""
        es = EventSystem()
        es._next_event_timer = 999
        save = _fresh_save()
        save.new_game(1)
        state = self._state(save)

        debuff_data = next(e for e in EVENTS if e["type"] == "debuff")
        debuff = ActiveEvent(debuff_data, state)
        es.active_buffs.append(debuff)

        results = es.update(debuff.time_left + 0.1, state)
        self.assertEqual(results[0]["type"], "debuff_survived")
        self.assertEqual(es.active_buffs, [])

    def test_handle_click_does_not_count_challenge_clicks(self):
        """Клик по интерфейсу не должен крутить прогресс challenge."""
        es = EventSystem()
        save = _fresh_save()
        save.new_game(1)
        state = self._state(save)

        challenge_data = next(e for e in EVENTS if e["type"] == "challenge")
        ev = ActiveEvent(challenge_data, state)
        es.active_events.append(ev)

        self.assertIsNone(es.handle_click(10, 10, state))
        self.assertEqual(ev.challenge_clicks, 0)


class EventResultHandlingTests(unittest.TestCase):
    """Обработка результатов ивентов и трекер «деньги без покупок»."""

    def setUp(self):
        from screens.game_screen import GameScreen
        self.save = _fresh_save()
        self.save.new_game(1)
        self.screen = GameScreen(1280, 720, self.save, mock.MagicMock(),
                                 LocaleManager())

    def test_event_stats_are_incremented(self):
        self.screen._handle_event_result({"type": "debuff_survived"}, None, None)
        self.screen._handle_event_result({"type": "challenge_failed"}, None, None)
        self.screen._handle_event_result({"type": "golden_missed"}, None, None)
        self.assertEqual(self.save.get_save_data("debuffs_survived"), 1)
        self.assertEqual(self.save.get_save_data("challenges_failed"), 1)
        self.assertEqual(self.save.get_save_data("golden_missed"), 1)

    def test_event_rewards_count_toward_no_buy_tracker(self):
        self.screen._handle_event_result(
            {"type": "challenge_complete", "reward": 250}, None, None
        )
        self.assertEqual(
            self.save.get_save_data("money_earned_without_buying"), 250
        )
        self.screen._handle_event_result(
            {"type": "golden_caught", "reward": 100}, None, None
        )
        self.assertEqual(
            self.save.get_save_data("money_earned_without_buying"), 350
        )

    def test_passive_income_counts_toward_no_buy_tracker(self):
        self.screen._add_no_buy_earnings(12.5)
        self.screen._add_no_buy_earnings(7.5)
        self.assertEqual(
            self.save.get_save_data("money_earned_without_buying"), 20.0
        )


class AchievementBonusTests(unittest.TestCase):
    def test_bonuses_are_clamped_and_deduplicated(self):
        save = _fresh_save()
        save.new_game(1)
        save.update_save_data("achievements", ["survivor", "survivor"])
        save.set_prestige_upgrade_count("prestige_double_achievement", 1)
        tracker = AchievementTracker(save)
        bonuses = tracker.get_achievement_bonuses()
        self.assertLessEqual(bonuses["discount"], 0.90)
        self.assertLessEqual(bonuses["crit_chance"], 0.90)
        self.assertEqual(tracker.get_unlocked_count(), 1)


class PrestigeTests(unittest.TestCase):
    def test_starting_era_prestige_upgrade_applies(self):
        save = _fresh_save()
        save.new_game(1)
        save.set_prestige_upgrade_count("prestige_start_era2", 1)
        save.update_save_data("total_earned", 1_000_000_000)
        save.do_prestige(1)
        self.assertEqual(save.get_save_data("current_era"), 1)
        self.assertGreaterEqual(save.get_save_data("total_earned"), 10_000)


class ThemesShopTests(unittest.TestCase):
    def test_buy_and_equip_persist_to_save_slot(self):
        from screens.themes_shop import ThemesShopScreen
        save = _fresh_save()
        save.new_game(1)
        save.update_save_data("money", 1_000_000)
        screen = ThemesShopScreen(1280, 720, save, mock.MagicMock())

        screen._handle_theme_action("cyberpunk", "buy")
        self.assertTrue(save.is_theme_unlocked("cyberpunk"))
        reloaded = _fresh_save()
        reloaded.load_game(1)
        self.assertLess(reloaded.get_save_data("money"), 1_000_000)

        screen._handle_theme_action("cyberpunk", "equip")
        self.assertEqual(save.get_save_data("current_theme"), "cyberpunk")
        self.assertEqual(_fresh_save().load_game(1).get("current_theme"),
                         "cyberpunk")


class UpgradeTreeTests(unittest.TestCase):
    def test_nodes_fit_narrow_screen(self):
        from screens.upgrade_tree import UpgradeTreeScreen
        from data.upgrades import CATEGORIES, CATEGORY_ORDER, get_upgrades_by_branch

        save = _fresh_save()
        save.new_game(1)
        tree = UpgradeTreeScreen(800, 600, save, mock.MagicMock(), mock.MagicMock())
        for cat in CATEGORY_ORDER:
            tree._selected_category = cat
            tree._recalc_node_size()
            max_nodes = max(
                len(get_upgrades_by_branch(cat, br))
                for br in CATEGORIES[cat]["branches"]
            )
            row_w = max_nodes * tree.NODE_W + (max_nodes - 1) * tree.NODE_GAP_X
            self.assertLessEqual(row_w, tree.sw - 60, cat)

    def test_buy_keeps_achievement_bonuses(self):
        from screens.upgrade_tree import UpgradeTreeScreen
        from economy import Economy

        save = _fresh_save()
        save.new_game(1)
        save.update_save_data("money", 100_000)
        save.add_achievement("secret_hoarder")  # +5% all_multiplier
        economy = Economy(save)
        tracker = AchievementTracker(save)
        economy.recalculate(tracker.get_achievement_bonuses())
        base_all = economy.all_multiplier
        self.assertGreater(base_all, 1.0)

        tree = UpgradeTreeScreen(1280, 720, save, mock.MagicMock(),
                                 economy, achievement_tracker=tracker)
        tree._try_buy("mouse_1")
        self.assertEqual(economy.all_multiplier, base_all)


class BackgroundEffectTests(unittest.TestCase):
    def test_bat_alive_uses_screen_bounds(self):
        from effects.bg_effects import Bat
        bat = Bat(2560, 1440)
        bat.x, bat.y = 2100, 1200
        bat.update(0.016, 2560, 1440)
        self.assertTrue(bat.alive)


class LocaleCompletenessTests(unittest.TestCase):
    def test_all_theme_effect_names_translated(self):
        from locales import lang_en, lang_ru
        for strings in (lang_en.STRINGS, lang_ru.STRINGS):
            for theme_id in THEME_ORDER:
                effect = get_theme(theme_id).get("bg_effect", "none")
                self.assertIn(f"effect_{effect}", strings["themes"])


if __name__ == "__main__":
    unittest.main()
