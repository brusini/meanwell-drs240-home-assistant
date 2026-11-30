#!/usr/bin/env python3
"""Run drs240_charge_restart.yaml in a real Home Assistant against a simulated DRS-240.

The simulation replaces the DRS sensors and the AC input switch with helpers, shortens the waiting
times of the package, and plays five scenarios:

  A  the charge is stuck and one interruption restarts it
  B  the charge is stuck and no interruption helps
  C  the charge is stuck, but the battery is below the voltage limit
  D  a restart was cut short while the switch was off (the guard has to switch it on)
  E  the automation is run by hand (one test interruption)

It checks what the automations did with the switch and which messages they sent.
Usage: python .github/scripts/charge_restart_sim.py [image]
"""
import datetime as dt
import pathlib
import re
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PACKAGE = ROOT / "homeassistant" / "packages" / "drs240_charge_restart.yaml"
WORK = ROOT / "ci-sim"
IMAGE = sys.argv[1] if len(sys.argv) > 1 else "ghcr.io/home-assistant/home-assistant:stable"
NAME = "drs-charge-restart-sim"
OFF_SECONDS = 4

# Shorter waiting times, so that the run takes minutes. Each text must occur exactly once.
SPEED_UP = [
    ('        for: "00:05:00"', '        for: "00:00:05"'),
    ("timedelta(hours=1)", "timedelta(seconds=2)"),
    ("off_seconds: 15 ", f"off_seconds: {OFF_SECONDS} "),
    ('- delay: "00:02:00"', '- delay: "00:00:08"'),
    ('        for: "00:03:00"', '        for: "00:00:20"'),
    ("total_seconds() > 170", "total_seconds() > 15"),
]

CONFIGURATION = """\
homeassistant:
  packages: !include_dir_named packages

logger:
  default: warning

system_log:

input_boolean:
  sim_plug:
    initial: true
  sim_cc:
    initial: false
  sim_heals:
    initial: true

input_number:
  sim_ibat:
    min: -20
    max: 20
    step: 0.01
    initial: 0.02
    mode: box
  sim_vbat:
    min: 0
    max: 20
    step: 0.01
    initial: 13.8
    mode: box

template:
  - binary_sensor:
      - name: DRS link
        state: "{{ true }}"
      - name: DRS AC fail
        state: "{{ is_state('input_boolean.sim_plug', 'off') }}"
      - name: DRS charge stage CC
        state: "{{ is_state('input_boolean.sim_cc', 'on') }}"
  - sensor:
      - name: DRS battery current
        state: "{{ states('input_number.sim_ibat') }}"
      - name: DRS battery voltage
        state: "{{ states('input_number.sim_vbat') }}"
      - name: DRS battery SOC
        state: "97"
      - name: DRS charge status raw
        state: "2"
  - switch:
      - name: DRS AC input
        state: "{{ is_state('input_boolean.sim_plug', 'on') }}"
        turn_on:
          - action: input_boolean.turn_on
            target:
              entity_id: input_boolean.sim_plug
        turn_off:
          - action: input_boolean.turn_off
            target:
              entity_id: input_boolean.sim_plug

script:
  drs_notify:
    mode: queued
    max: 10
    fields:
      title:
        selector:
          text:
      message:
        selector:
          text:
    sequence:
      - action: system_log.write
        data:
          level: warning
          message: "SIM NOTIFY [{{ title }}] {{ message | replace('\\n', ' ') }}"
  sim_log:
    mode: queued
    max: 20
    fields:
      text:
        selector:
          text:
    sequence:
      - action: system_log.write
        data:
          level: warning
          message: "SIM {{ text }}"
  sim_reset:
    sequence:
      - action: input_boolean.turn_off
        target:
          entity_id: input_boolean.sim_cc
      - action: input_number.set_value
        target:
          entity_id: input_number.sim_ibat
        data:
          value: 0.02
      - action: input_number.set_value
        target:
          entity_id: input_number.sim_vbat
        data:
          value: 13.8
      - delay: 5
  sim_stuck:
    sequence:
      - action: input_boolean.turn_on
        target:
          entity_id: input_boolean.sim_cc
      - action: input_number.set_value
        target:
          entity_id: input_number.sim_ibat
        data:
          value: -1.7

automation:
  - id: sim_plug_log
    alias: sim plug log
    mode: queued
    max: 20
    triggers:
      - trigger: state
        entity_id: switch.drs_ac_input
    actions:
      - action: script.sim_log
        data:
          text: "PLUG {{ trigger.to_state.state }}"

  # The simulated unit: when AC returns, the charge starts 2 s later, if the scenario allows it
  - id: sim_unit
    alias: sim unit
    mode: restart
    triggers:
      - trigger: state
        entity_id: input_boolean.sim_plug
        from: "off"
        to: "on"
    conditions:
      - condition: state
        entity_id: input_boolean.sim_heals
        state: "on"
    actions:
      - delay: 2
      - action: input_number.set_value
        target:
          entity_id: input_number.sim_ibat
        data:
          value: 6.1

  - id: sim_scenarios
    alias: sim scenarios
    triggers:
      - trigger: homeassistant
        event: start
    actions:
      - delay: 15
      - action: script.sim_log
        data:
          text: "SCENARIO A START"
      - action: input_boolean.turn_on
        target:
          entity_id: input_boolean.sim_heals
      - action: script.sim_stuck
      - delay: 30
      - action: script.sim_log
        data:
          text: >-
            SCENARIO A END flag={{ states('input_boolean.drs_charge_restart_active') }}
            plug={{ states('switch.drs_ac_input') }} stuck={{ states('binary_sensor.drs_cc_but_discharging') }}
      - action: script.sim_reset

      - action: script.sim_log
        data:
          text: "SCENARIO B START"
      - action: input_boolean.turn_off
        target:
          entity_id: input_boolean.sim_heals
      - action: script.sim_stuck
      - delay: 60
      - action: script.sim_log
        data:
          text: >-
            SCENARIO B END flag={{ states('input_boolean.drs_charge_restart_active') }}
            plug={{ states('switch.drs_ac_input') }} stuck={{ states('binary_sensor.drs_cc_but_discharging') }}
      - action: script.sim_reset

      - action: script.sim_log
        data:
          text: "SCENARIO C START"
      - action: input_number.set_value
        target:
          entity_id: input_number.sim_vbat
        data:
          value: 12.3
      - action: script.sim_stuck
      - delay: 15
      - action: script.sim_log
        data:
          text: >-
            SCENARIO C END flag={{ states('input_boolean.drs_charge_restart_active') }}
            plug={{ states('switch.drs_ac_input') }} stuck={{ states('binary_sensor.drs_cc_but_discharging') }}
      - action: script.sim_reset

      - action: script.sim_log
        data:
          text: "SCENARIO D START"
      - action: input_boolean.turn_on
        target:
          entity_id: input_boolean.drs_charge_restart_active
      - action: input_boolean.turn_off
        target:
          entity_id: input_boolean.sim_plug
      - delay: 40
      - action: script.sim_log
        data:
          text: >-
            SCENARIO D END flag={{ states('input_boolean.drs_charge_restart_active') }}
            plug={{ states('switch.drs_ac_input') }} stuck={{ states('binary_sensor.drs_cc_but_discharging') }}
      - action: script.sim_reset

      - action: script.sim_log
        data:
          text: "SCENARIO E START"
      - action: automation.trigger
        target:
          entity_id: automation.drs_charge_restart
        data:
          skip_condition: true
      - delay: 20
      - action: script.sim_log
        data:
          text: >-
            SCENARIO E END flag={{ states('input_boolean.drs_charge_restart_active') }}
            plug={{ states('switch.drs_ac_input') }} stuck={{ states('binary_sensor.drs_cc_but_discharging') }}
      - action: script.sim_log
        data:
          text: "DONE"
"""

LINE = re.compile(r"^([0-9-]{10} [0-9:]{8}\.[0-9]+)\S* \S+ .*?\] SIM (.*)$")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def prepare() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    (WORK / "packages").mkdir(parents=True)
    text = PACKAGE.read_text(encoding="utf-8")
    for old, new in SPEED_UP:
        if text.count(old) != 1:
            sys.exit(f"The package changed: expected exactly one {old!r}, found {text.count(old)}")
        text = text.replace(old, new)
    (WORK / "packages" / PACKAGE.name).write_text(text, encoding="utf-8")
    (WORK / "configuration.yaml").write_text(CONFIGURATION, encoding="utf-8")


def docker(*args: str, check: bool = True) -> str:
    result = subprocess.run(["docker", *args], capture_output=True, text=True)
    if check and result.returncode:
        sys.exit(f"docker {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout + result.stderr


def run() -> str:
    docker("rm", "-f", NAME, check=False)
    docker("run", "-d", "--name", NAME, "-v", f"{WORK}:/config", IMAGE)
    deadline = time.time() + 480
    log = ""
    while time.time() < deadline:
        time.sleep(10)
        log = ANSI.sub("", docker("logs", NAME, check=False))
        if "] SIM DONE" in log:
            break
    docker("rm", "-f", NAME, check=False)
    return log


def check(log: str) -> list[str]:
    events = []
    for line in log.splitlines():
        match = LINE.match(line)
        if match:
            stamp = dt.datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S.%f").timestamp()
            events.append((stamp, match.group(2).strip()))
    print("Events of the simulation:")
    start = events[0][0] if events else 0
    for stamp, text in events:
        print(f"  {stamp - start:7.1f} s  {text}")

    problems = []
    if not any(text == "DONE" for _, text in events):
        return ["The simulation did not finish"]

    def scenario(letter: str):
        inside = False
        part = []
        end = ""
        for stamp, text in events:
            if text == f"SCENARIO {letter} START":
                inside = True
            elif text.startswith(f"SCENARIO {letter} END"):
                end = text
                inside = False
            elif inside:
                part.append((stamp, text))
        plug = [(stamp, text.split()[1]) for stamp, text in part if text.startswith("PLUG ")]
        notes = [text for _, text in part if text.startswith("NOTIFY ")]
        return plug, notes, end

    def expect(condition: bool, text: str) -> None:
        if not condition:
            problems.append(text)

    def interruptions(letter: str, plug, count: int) -> None:
        states = [state for _, state in plug]
        expect(states == ["off", "on"] * count, f"{letter}: switch went {states}, expected {count} x off, on")
        for first in range(0, len(plug) - 1, 2):
            gap = plug[first + 1][0] - plug[first][0]
            expect(OFF_SECONDS - 1.5 <= gap <= OFF_SECONDS + 4, f"{letter}: AC was off for {gap:.1f} s, expected about {OFF_SECONDS} s")

    plug, notes, end = scenario("A")
    interruptions("A", plug, 1)
    expect(len(notes) == 1 and "attempt 1 of 3" in notes[0] and "no longer discharging" in notes[0], f"A: messages {notes}")
    expect("flag=off plug=on stuck=off" in end, f"A: end state {end!r}")

    plug, notes, end = scenario("B")
    interruptions("B", plug, 3)
    expect(len(notes) == 1 and "charge restart failed" in notes[0] and "3 times" in notes[0], f"B: messages {notes}")
    expect("flag=off plug=on stuck=on" in end, f"B: end state {end!r}")

    plug, notes, end = scenario("C")
    expect(not plug, f"C: the switch was operated below the voltage limit: {plug}")
    expect(len(notes) == 1 and "below the limit of 12.5 V" in notes[0] and "not interrupted" in notes[0], f"C: messages {notes}")
    expect("flag=off plug=on stuck=on" in end, f"C: end state {end!r}")

    plug, notes, end = scenario("D")
    states = [state for _, state in plug]
    expect(states == ["off", "on"], f"D: switch went {states}, expected off, on")
    if states == ["off", "on"]:
        gap = plug[1][0] - plug[0][0]
        expect(15 <= gap <= 35, f"D: the guard switched on after {gap:.1f} s, expected about 20 s")
    expect(len(notes) == 1 and "cut short" in notes[0] and "on again" in notes[0], f"D: messages {notes}")
    expect("flag=off plug=on" in end, f"D: end state {end!r}")

    plug, notes, end = scenario("E")
    interruptions("E", plug, 1)
    expect(len(notes) == 1 and "Test run" in notes[0] and "is not discharging" in notes[0], f"E: messages {notes}")
    expect("flag=off plug=on stuck=off" in end, f"E: end state {end!r}")

    for line in log.splitlines():
        if " ERROR " in line and ("charge_restart" in line or "DRS charge restart" in line or "drs_" in line):
            problems.append(f"Error in the log: {line[:300]}")
    return problems


def main() -> int:
    prepare()
    log = run()
    problems = check(log)
    if problems:
        print("\nFAILED:")
        for problem in problems:
            print("  -", problem)
        print("\nLast lines of the Home Assistant log:")
        print("\n".join(log.splitlines()[-80:]))
        return 1
    print("\nAll five scenarios passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
