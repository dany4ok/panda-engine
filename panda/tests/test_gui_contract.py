import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GUI_PATH = ROOT / "panda" / "gui.ps1"
MANAGER_PATH = ROOT / "panda" / "panda.ps1"
XAML_NS = {
    "x": "http://schemas.microsoft.com/winfx/2006/xaml",
    "p": "http://schemas.microsoft.com/winfx/2006/xaml/presentation",
}


def extract_xaml(source: str) -> str:
    match = re.search(r"\[xml\]\$xaml\s*=\s*@'\s*(.*?)\s*'@", source, re.DOTALL)
    if not match:
        raise AssertionError("Could not find the embedded WPF XAML document")
    return match.group(1)


def extract_braced_block(source: str, marker: str) -> str:
    marker_start = source.index(marker)
    open_brace = source.index("{", marker_start)
    depth = 0
    for index in range(open_brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[open_brace + 1 : index]
    raise AssertionError(f"Unclosed block after {marker!r}")


class PandaGuiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gui = GUI_PATH.read_text(encoding="utf-8-sig")
        cls.manager = MANAGER_PATH.read_text(encoding="utf-8-sig")
        cls.xaml = ET.fromstring(extract_xaml(cls.gui))

    def test_library_remains_default_and_settings_monitor_exist(self):
        tabs = self.xaml.findall(".//p:TabControl/p:TabItem", XAML_NS)
        self.assertGreaterEqual(len(tabs), 3)
        self.assertEqual(tabs[0].attrib["Header"], "Model Library")
        self.assertEqual(tabs[1].attrib["Header"], "Settings")
        self.assertEqual(tabs[2].attrib["Header"], "Monitor")

    def test_gui_launcher_does_not_depend_on_console(self):
        launcher = (ROOT / "panda" / "panda-launcher.cs").read_text(encoding="utf-8-sig")
        wrapper = (ROOT / "START.bat").read_text(encoding="utf-8-sig")
        helper = (ROOT / "panda" / "launch-gui.vbs").read_text(encoding="utf-8-sig")
        self.assertIn('--console', launcher)
        self.assertIn('wscript.exe', launcher)
        self.assertIn('powershell.exe', launcher)
        self.assertIn('panda.exe', wrapper.lower())
        self.assertIn('shell.Run command, 0, False', helper)
        self.assertIn('[PandaGuiConsole]::FreeConsole()', self.gui)

    def test_model_progress_reports_real_download_bytes_and_indeterminate_loading(self):
        names = {element.attrib.get(f"{{{XAML_NS['x']}}}Name") for element in self.xaml.iter()}
        self.assertTrue({"ActionProgress", "ActionProgressText"}.issubset(names))
        self.assertIn("PANDA_DOWNLOAD", self.manager)
        self.assertIn("100.0 * $downloaded / $total", self.gui)
        self.assertIn("the backend does not report a percentage", self.gui)

    def test_failed_action_includes_launcher_diagnostics(self):
        reader = extract_braced_block(self.gui, "function Read-ManagerResult")
        self.assertIn("ERROR|WARNING", reader)
        self.assertIn("$result.message", reader)

    def test_panda_inspired_controls_are_present(self):
        names = {element.attrib.get(f"{{{XAML_NS['x']}}}Name") for element in self.xaml.iter()}
        self.assertTrue(
            {
                "SettingsModelBox",
                "ContextBox",
                "GameModeToggle",
                "SaveSettingsButton",
                "HardwareRefreshButton",
                "MetricGpu",
                "MetricVram",
                "MetricTemperature",
                "MetricCpuRam",
                "ContextFillValue",
            }.issubset(names)
        )

    def test_monitor_has_task_and_throughput_stats(self):
        names = {element.attrib.get(f"{{{XAML_NS['x']}}}Name") for element in self.xaml.iter()}
        self.assertTrue(
            {"StatTts", "StatTsr", "StatTtft", "StatAvgTps", "StatReadPs", "TaskStatsNote"}.issubset(names)
        )
        self.assertIn("function Update-TaskStats(", self.gui)
        self.assertIn("Update-TaskStats $metrics", self.gui)
        self.assertIn("prompt_ms proxy", self.gui)

    def test_tray_hides_on_close_and_can_exit(self):
        self.assertIn("System.Windows.Forms.NotifyIcon", self.gui)
        closing_block = extract_braced_block(self.gui, "$script:Window.Add_Closing({")
        self.assertIn("$eventArgs.Cancel = $true", closing_block)
        self.assertIn("$script:Window.Hide()", closing_block)
        tray_block = self.gui[self.gui.index("$script:TrayMenu = New-Object"):self.gui.index("$script:TrayIcon.Visible = $true")]
        for label in ("Open Panda Engine", "Exit", "INSTALLED MODELS"):
            self.assertIn(label, tray_block)
        self.assertIn("Update-TrayMenu", self.gui)

    def test_close_hides_to_tray_without_ending_the_message_loop(self):
        self.assertIn("$script:App = New-Object System.Windows.Application", self.gui)
        self.assertIn("$script:App.ShutdownMode = [System.Windows.ShutdownMode]::OnExplicitShutdown", self.gui)
        self.assertIn("$script:App.Run($script:Window)", self.gui)
        self.assertNotIn("ShowDialog()", self.gui)

    def test_tray_exit_stops_the_engine_before_closing(self):
        request_block = extract_braced_block(self.gui, "function Request-PandaExit {")
        self.assertIn("Start-ManagerAction 'Stop'", request_block)
        self.assertIn("$script:ExitAfterStop = $true", request_block)
        self.assertIn("Close-PandaWindow", request_block)
        exit_block = extract_braced_block(self.gui, "$exitItem.Add_Click(")
        self.assertIn("Request-PandaExit", exit_block)
        tick_block = extract_braced_block(self.gui, "$script:ActionTimer.Add_Tick({")
        self.assertIn("if ($script:ExitAfterStop -and $pending.Action -eq 'Stop')", tick_block)
        closed_block = extract_braced_block(self.gui, "function Close-PandaWindow {")
        self.assertIn("$script:ExitRequested = $true", closed_block)
        self.assertIn("$script:Window.Close()", closed_block)

    def test_second_launch_restores_the_running_window(self):
        claim_block = extract_braced_block(self.gui, "if (-not [PandaGuiInstance]::TryClaim())")
        self.assertIn("[PandaGuiInstance]::RequestShow()", claim_block)
        self.assertIn("exit", claim_block)
        initialized_block = extract_braced_block(self.gui, "$script:Window.Add_SourceInitialized({")
        self.assertIn("[PandaGuiInstance]::HookShow(", initialized_block)
        self.assertIn("$script:Window.Show()", initialized_block)
        self.assertIn("$script:Window.Activate()", initialized_block)

    def test_tray_menu_disposes_replaced_items_and_ninfer_note_states_lifetime(self):
        tray_block = extract_braced_block(self.gui, "function Update-TrayMenu {")
        self.assertIn("$item.Dispose()", tray_block)
        stats_block = extract_braced_block(self.gui, "function Update-TaskStats(")
        self.assertIn("NInfer lifetime totals", stats_block)
        self.assertNotIn("NInfer has no per-request log", stats_block)

    def test_speed_metric_is_explicitly_unreported_by_default(self):
        speed_metric = next(element for element in self.xaml.iter() if element.attrib.get(f"{{{XAML_NS['x']}}}Name") == "MetricSpeed")
        self.assertEqual(speed_metric.attrib["Text"], "Not reported")
        context_fill = next(element for element in self.xaml.iter() if element.attrib.get(f"{{{XAML_NS['x']}}}Name") == "ContextFillValue")
        self.assertEqual(context_fill.attrib["Text"], "Not reported")

    def test_page_badge_tracks_the_selected_section(self):
        names = {element.attrib.get(f"{{{XAML_NS['x']}}}Name") for element in self.xaml.iter()}
        self.assertTrue({"PageBadge", "CurrentPageLabel"}.issubset(names))
        self.assertIn("MainTabs.Add_SelectionChanged", self.gui)
        self.assertIn("$script:CurrentPageLabel.Text = $pageName.ToUpperInvariant()", self.gui)
        for name in ("MainTabs", "PageBadge", "CurrentPageLabel"):
            self.assertIn(f"$script:{name} = $script:Window.FindName('{name}')", self.gui)

    def test_demo_preview_does_not_dispatch_live_actions(self):
        start = self.gui.index("elseif ($script:PreviewState -in @('Demo','DemoLoading','DemoDownload'))")
        end = self.gui.index("elseif ($SkipInitialize)", start)
        preview_branch = self.gui[start:end]
        self.assertIn("Get-DemoStatus", preview_branch)
        self.assertIn("no live API query", preview_branch)
        self.assertNotIn("Start-ManagerAction", preview_branch)

    def test_demo_preview_blocks_status_and_hardware_sampling(self):
        manager_action = extract_braced_block(self.gui, "function Start-ManagerAction(")
        hardware_refresh = extract_braced_block(self.gui, "function Update-HardwareMetrics {")
        self.assertIn("if ($script:PreviewState)", manager_action)
        self.assertNotIn("$Action -ne 'Status'", manager_action)
        self.assertIn("if ($script:PreviewState)", hardware_refresh)
        demo_start = self.gui.index("elseif ($script:PreviewState -in @('Demo','DemoLoading','DemoDownload'))")
        demo_end = self.gui.index("elseif ($SkipInitialize)", demo_start)
        demo_branch = self.gui[demo_start:demo_end]
        for control in ("RefreshButton", "StopButton", "HardwareRefreshButton"):
            self.assertIn(f"$script:{control}.IsEnabled = $false", demo_branch)
        self.assertIn("QuickStartEnabled = [bool]($quickStartEnabled -and (-not [bool]$script:PreviewState))", self.gui)

    def test_context_and_game_mode_setters_are_next_start_preferences_only(self):
        context_block = extract_braced_block(self.manager, "'setcontext' {")
        game_mode_block = extract_braced_block(self.manager, "'setgamemode' {")
        forbidden = ("Start-Model", "Stop-PandaEngine", "Stop-CurrentEngine", "Toggle-GameMode", "Start-Router")
        for action_block in (context_block, game_mode_block):
            for operation in forbidden:
                self.assertNotIn(operation, action_block)
            self.assertIn("Save-State", action_block)
        self.assertIn("$Context -notin @(65536, 90112, 98304, 131072)", context_block)
        self.assertIn("$m.kind -ne 'mini'", game_mode_block)
        self.assertIn("no backend was stopped or restarted", game_mode_block)
        self.assertIn("if ([int]$s.context -notin $allowedContext)", self.manager)
        self.assertIn("$modeValue -eq 'true' -and -not (Test-GameGuard)", game_mode_block)

    def test_parallel_conversation_validation_guards_unsupported_context(self):
        context_block = extract_braced_block(self.manager, "'setcontext' {")
        self.assertIn("$Concurrency -notin @(1, 2)", context_block)
        self.assertIn("$effectiveConcurrency -eq 2 -and $Context -gt 90112", context_block)
        self.assertIn("if ($activeForContext -and [string]$activeForContext.kind -eq 'inkling' -and [int]$s.context -gt 90112 -and [int]$s.concurrency -eq 2)", self.manager)
        self.assertIn("if ($Concurrency -ge 0) { $s.concurrency = [int]$Concurrency }", context_block)
        self.assertIn("Update-ConcurrencyAvailability", self.gui)

    def test_parallel_conversation_reaches_launcher_and_gui(self):
        launcher = (ROOT / "panda" / "legacy" / "start.ps1").read_text(encoding="utf-8-sig")
        launch_block = extract_braced_block(launcher, "function Start-Ninfer(")
        self.assertIn("$c.PSObject.Properties['concurrency']", launch_block)
        self.assertIn("' --max-concurrency ' + [string]$concurrency", launch_block)
        self.assertIn("--concurrent-prefill", launch_block)
        self.assertIn("2 - two conversations at once", self.gui)
        self.assertIn("88K tokens", self.gui)
        self.assertIn("$cfg | Add-Member -NotePropertyName concurrency", self.manager)
        self.assertIn("concurrency    = [int]$s.concurrency", self.manager)

    def test_gyro_stop_requires_explicit_manager_authorization(self):
        stop_block = extract_braced_block(self.manager, "function Stop-CurrentEngine(")
        start_block = extract_braced_block(self.manager, "function Start-Model(")
        self.assertIn("function Get-GyroBackendOwners($Owners)", self.manager)
        self.assertNotIn("Get-BackendOwnerValidationState $owner", extract_braced_block(self.manager, "function Get-GyroBackendOwners("))
        self.assertIn("$gyroOwners.Count -gt 0 -and -not $AuthorizeGyroStop", stop_block)
        self.assertIn("$gyroOwners.Count -gt 0 -and -not $AuthorizeGyroStop", start_block)
        self.assertIn("requiresGyroStopAuthorization = $true", self.manager)
        self.assertIn("[switch]$AuthorizeGyroStop", self.manager)
        self.assertIn("-AuthorizeGyroStop", self.gui)
        self.assertIn("Continue only if you explicitly authorize stopping Gyro-S.", self.gui)
        self.assertIn("If a Gyro-S ownership record exists", self.gui)

    def test_failed_gyro_start_does_not_terminate_without_authorization(self):
        start_block = extract_braced_block(self.manager, "function Start-Model(")
        preserve_block = extract_braced_block(self.manager, "function Preserve-GyroAfterStartFailure(")
        self.assertGreaterEqual(start_block.count("Preserve-GyroAfterStartFailure"), 5)
        self.assertIn("$AuthorizeGyroStop -or -not $Process", preserve_block)
        self.assertIn("was not terminated because no stop authorization was given", preserve_block)
        self.assertIn("Gyro-S did not pass startup checks", self.manager)

    def test_start_stop_timeout_does_not_kill_child_process_tree(self):
        timeout_start = self.gui.index("$timedOut = $script:PendingAction")
        timeout_end = self.gui.index("Start-ManagerAction 'Status'", timeout_start)
        timeout_block = self.gui[timeout_start:timeout_end]
        taskkill_guard = extract_braced_block(self.gui, "if ($timedOut.Action -notin @('Start','Stop'))")
        self.assertIn("taskkill.exe", taskkill_guard)
        self.assertIn("Stop-Process -Id $timedOut.Process.Id", timeout_block)
        self.assertIn("Only the manager process was stopped; child backend processes were left untouched.", timeout_block)

    def test_game_mode_never_silently_falls_back_to_standard_start(self):
        start_block = extract_braced_block(self.manager, "function Start-Model(")
        self.assertIn("$m.kind -eq 'mini' -and $s.gameMode -and -not (Test-GameGuard)", start_block)
        self.assertIn("MiniCPM was not started in standard mode.", start_block)
        self.assertNotIn("starting MiniCPM in normal mode instead", start_block)

    def test_model_cards_expose_one_install_or_start_button(self):
        # v0.4.9: each card keeps its single primary action (Install or Start
        # now) and gains a separate destructive Uninstall button.
        self.assertIn('Content="{Binding InstallButtonContent}" Tag="QuickStart"', self.gui)
        self.assertIn('IsEnabled="{Binding ButtonEnabled}"', self.gui)
        self.assertNotIn('Tag="ModelAction"', self.gui)
        self.assertNotIn("Set active", self.gui)
        self.assertIn("function Start-RowModel(", self.gui)
        start_block = extract_braced_block(self.gui, "function Start-RowModel(")
        self.assertNotIn("MessageBox", start_block)
        self.assertIn("Start-ManagerAction 'Start'", start_block)
        self.assertIn("QuickStartEnabled = [bool]($quickStartEnabled -and (-not [bool]$script:PreviewState))", self.gui)

    def test_model_cards_expose_uninstall_button_with_confirmation(self):
        self.assertIn('Content="Uninstall" Tag="Uninstall"', self.gui)
        self.assertIn('IsEnabled="{Binding UninstallEnabled}"', self.gui)
        self.assertIn('Style="{StaticResource DangerButton}"', self.gui)
        # The card dispatches on Tag, and Uninstall asks before deleting.
        handler = extract_braced_block(self.gui, "$script:ModelsList.AddHandler(")
        self.assertIn("[string]$button.Tag -eq 'Uninstall'", handler)
        self.assertIn("Confirm uninstall", handler)
        self.assertIn("[Windows.MessageBoxButton]::YesNo", handler)
        self.assertIn("Start-ManagerAction 'Uninstall'", handler)
        # Enabled only for installed, non-serving models, never in preview.
        self.assertIn(
            "UninstallEnabled = [bool]($model.installed -and (-not $model.running) -and (-not [bool]$script:PreviewState))",
            self.gui,
        )
        self.assertIn("'Uninstall' { 'Uninstalling model: deleting its files from disk...' }", self.gui)
        self.assertIn("'Uninstall' { 1800 }", self.gui)

    def test_uninstall_action_is_guarded(self):
        block = extract_braced_block(self.manager, "'uninstall' {")
        # Path guard runs before any deletion and rejects escapes from models\.
        self.assertIn("[System.IO.Path]::GetFullPath", block)
        self.assertIn("resolves outside the models folder", block)
        # Absolute/drive-letter-embedded targets must refuse with the
        # designed message, not fail loudly with a .NET exception.
        self.assertIn("try {", block)
        self.assertIn("catch {", block)
        guard_index = block.index("try {")
        self.assertLess(guard_index, block.index("Remove-Item"))
        self.assertLess(block.index("resolves outside the models folder"), block.index("Remove-Item"))
        # Serving models are refused.
        self.assertIn("is serving; stop it before uninstalling", block)
        self.assertIn("Get-NetTCPConnection", block)
        # Regression (v0.4.9 bug): a single listener unrolls to a bare
        # CimInstance whose .Count is empty, so the refusal must collect the
        # query result with @() and also check the route's listener process.
        self.assertIn("@(if ($port -gt 0) { Get-NetTCPConnection", block)
        self.assertIn("$routeProcAlive", block)
        self.assertIn("-or $routeProcAlive", block)
        # Route missing or unreadable with the backend port occupied: refuse
        # rather than delete files of an unidentifiable backend.
        self.assertIn("Route could not be read", block)
        self.assertIn("if (-not $route", block)
        # Deletion happens under the lifecycle lock and updates state.
        self.assertIn("Enter-BackendLifecycleLock", block)
        self.assertLess(block.index("Enter-BackendLifecycleLock"), block.index("Remove-Item"))
        self.assertIn("Exit-BackendLifecycleLock", block)
        self.assertIn("$s.downloaded", block)
        self.assertIn("$s.active", block)
        # Dry run must not delete.
        self.assertIn("$DryRun", block)
        self.assertLess(block.index("$DryRun"), block.index("Remove-Item"))
        # Uninstall never stops or starts backends itself.
        for operation in ("Start-Model", "Stop-PandaEngine", "Stop-CurrentEngine", "Start-Router"):
            self.assertNotIn(operation, block)

    def test_launcher_routes_extra_flags_to_console(self):
        launcher = (ROOT / "panda" / "panda-launcher.cs").read_text(encoding="utf-8-sig")
        marker = 'if (!string.IsNullOrWhiteSpace(extras))'
        self.assertIn(marker, launcher)
        self.assertIn('console = true;', launcher[launcher.index(marker):launcher.index(marker) + 120])

    def test_managed_providers_come_from_catalog(self):
        catalog = json.loads((ROOT / "panda" / "catalog.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(catalog["managedProviders"], ["ninfer", "panda-mini", "panda", "panda-qwen4"])
        self.assertIn("@($script:cat.managedProviders)", self.manager)
        self.assertNotIn("'panda','ninfer','panda-mini','panda','panda'", self.manager)

    def test_console_game_mode_toggle_is_next_start_only(self):
        toggle_block = extract_braced_block(self.manager, "function Toggle-GameMode(")
        self.assertNotIn("Stop-MiniBackend", toggle_block)
        self.assertIn("running backend was not changed", toggle_block)
        self.assertIn("next MiniCPM START", toggle_block)


class PandaInstallContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager = MANAGER_PATH.read_text(encoding="utf-8-sig")
        cls.catalog = json.loads((ROOT / "panda" / "catalog.json").read_text(encoding="utf-8-sig"))
        cls.components = json.loads((ROOT / "panda" / "components.json").read_text(encoding="utf-8-sig"))

    def test_qwen4_context_values_survive_state_normalization(self):
        block = extract_braced_block(self.manager, "function Get-State")
        self.assertIn("'qwen4'", block)
        self.assertIn("32768, 65536, 131072, 262144, 524288", block)
        self.assertIn("function Get-ModelContext", self.manager)
        self.assertIn("Get-ModelContext $s $m", self.manager)

    def test_components_manifest_is_complete(self):
        components = self.components["components"]
        self.assertTrue(components, "components.json lists no components")
        kinds = set()
        for component in components:
            with self.subTest(component=component["id"]):
                self.assertTrue(component["url"].startswith("https://"), component["id"])
                self.assertGreater(int(component["bytes"]), 0)
                self.assertRegex(component["sha256"], r"^[0-9a-f]{64}$")
                self.assertTrue(component["target"])
                self.assertTrue(component["marker"])
                self.assertIn(self.components["version"], component["url"])
                kinds.update(component["models"])
        self.assertIn("mini", kinds)
        self.assertIn("gyro", kinds)

    def test_every_catalog_model_can_be_installed(self):
        catalog_models = {m["id"]: m for m in self.catalog["models"]}
        self.assertEqual(len(catalog_models), 6)
        for model_id, model in catalog_models.items():
            with self.subTest(model=model_id):
                if model["kind"] == "inkling":
                    self.assertTrue(model.get("url"), "inkling needs a download URL")
                elif model["kind"] == "mini":
                    self.assertTrue(model.get("files"), "mini needs its model files")
                elif model["kind"] == "gyro":
                    self.assertTrue(model.get("files"), "gyro needs its model files")
                    self.assertTrue(model.get("build", {}).get("pack"))
                    self.assertTrue(model.get("build", {}).get("mtp"))
                elif model["kind"] == "qwen4":
                    self.assertTrue(model.get("serverConfig"), "qwen4 needs a server config")
                else:
                    self.fail("unknown model kind " + str(model["kind"]))

    def test_component_marker_is_relative_to_its_target(self):
        block = extract_braced_block(self.manager, "function Test-Component($c)")
        self.assertIn('Join-Path $script:Repo ([string]$c.target)', block)
        self.assertIn('([string]$c.marker)', block)

    def test_repo_rooted_catalog_entries_are_repo_relative(self):
        roots = self.catalog["roots"]
        for key in ("knownMini", "knownMiniData", "knownGyro"):
            with self.subTest(root=key):
                self.assertFalse(roots[key][1:2] == ":", roots[key] + " is absolute")
        self.assertIn("IsPathRooted", self.manager)

    def test_installed_check_covers_the_components_of_each_kind(self):
        block = extract_braced_block(self.manager, "function Test-Model($m)")
        self.assertIn("Test-ComponentMarkers 'mini'", block)
        self.assertIn("Test-ComponentMarkers 'gyro'", block)
        markers = extract_braced_block(self.manager, "function Test-ComponentMarkers(")
        self.assertIn("-contains $Kind", markers)
        self.assertIn("$comps.Count -eq 0", markers)
        self.assertIn("Test-Component $c", markers)

    def test_extraction_never_writes_a_half_target(self):
        block = extract_braced_block(self.manager, "function Expand-ArchiveFile(")
        self.assertIn("'.extracting'", block)
        self.assertLess(block.index("$staging"), block.index("Move-Item"))
        ensure = extract_braced_block(self.manager, "function Ensure-Component($c)")
        self.assertIn("finally", ensure)
        self.assertIn("Remove-Item -LiteralPath $tmp", ensure)
        self.assertIn("Update-ServerConfigPaths", ensure)

    def test_server_config_rewrite_is_guarded_and_backed_up(self):
        block = extract_braced_block(self.manager, "function Update-ServerConfigPaths")
        self.assertIn("$rootEnds", block)
        self.assertIn(".bak", block); self.assertIn("System.IO.File]::Replace", block); self.assertIn("UTF8Encoding($false)", block)
        self.assertNotIn("$stale -notmatch", block)

    def test_model_files_are_checked_where_install_writes_them(self):
        block = extract_braced_block(self.manager, "function Test-Model($m)")
        self.assertIn("Join-Path $script:Repo $f.target", block)
        self.assertNotIn("knownMiniData", block)
        for model in self.catalog["models"]:
            for entry in model.get("files", []):
                with self.subTest(model=model["id"], target=entry["target"]):
                    self.assertTrue(entry["target"].startswith("models\\"), entry["target"])

    def test_install_marks_a_model_only_after_test_model_passes(self):
        install_block = extract_braced_block(self.manager, "'install' {")
        self.assertIn("Ensure-Model $m", install_block)
        self.assertLess(install_block.index("Ensure-Model $m"), install_block.index("Save-State"))
        self.assertNotIn("is bundled", install_block)

    def test_ensure_model_rechecks_before_success_and_gyro_data_is_packaged(self):
        ensure_block = extract_braced_block(self.manager, "function Ensure-Model($m)")
        self.assertIn("Ensure-Components", ensure_block)
        self.assertIn("if (-not (Test-Model $m))", ensure_block)
        self.assertIn("NOT marked installed", ensure_block)
        gyro = next(m for m in self.catalog["models"] if m["id"] == "gyro-s")
        targets = {c["target"] for c in self.components["components"]}
        self.assertIn(gyro["build"]["pack"], targets)
        self.assertIn(gyro["build"]["mtp"], targets)
        self.assertTrue(gyro.get("files"), "gyro still downloads its GGUF and mmproj")


if __name__ == "__main__":
    unittest.main()