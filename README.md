# rpruden Home Assistant add-on repository

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Frpruden%2Fhassio-addons)

## Add-ons

This repository contains the following add-ons:

### [Open WebUI](./open_webui)

Self-hosted AI chat interface for Ollama and OpenAI-compatible APIs. Extends the
official Open WebUI image (tracks its latest release); stock Open WebUI, with
optional opt-in Open WebUI Extras patches (see its DOCS.md).

### [Open Terminal](./open_terminal)

Sandboxed terminal API for AI agents — the Open Terminal server Open WebUI
connects to. Tracks the upstream release.

### [Open WebUI Apps](./open_webui_apps)

Apps server (OA) for Open WebUI Extras — the runtime container for the Open
WebUI Extras apps (Channel Assistant, Personal Assistant, ...).

### [Generic Proxy](./generic_proxy)

A Home Assistant sidebar panel that proxies to any one URL on your LAN
(through Home Assistant ingress).

### [Neolink](./neolink)

Runs Neolink (Reolink camera bridge) directly as an add-on (RTSP / MQTT / dual).

### [RADVD DHCPv6](./radvd_addon)

Router Advertisement Daemon (radvd) with DHCPv6.
