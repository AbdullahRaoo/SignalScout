"""Keysight solution-area knowledge base.

PROVENANCE — read this before trusting anything here.

The build spec asked for a crawl of public keysight.com solution pages. We
could not do that honestly: keysight.com sits behind a Cloudflare bot
challenge that returns HTTP 403 to well-behaved automated clients (verified
July 2026 against the site, its sitemaps, and its blog). Repeatedly retrying
until a request slips through is evasion, and this project's whole premise is
that it does not do that.

So this corpus is a CURATED SUMMARY of public, category-level test-and-
measurement information — the kind of thing printed on any product-category
page or in a standards overview. It contains no internal product data, no
pricing, no roadmap, and no invented specifications or model numbers.

It is UNOFFICIAL and NOT affiliated with or endorsed by Keysight Technologies.

Note on scope: these chunks provide *context for mapping signals to solution
areas*. They are never cited as evidence in a brief — every cited claim in a
brief points at a job posting, filing, or article URL, not at this file.
"""

from __future__ import annotations

DISCLAIMER = (
    "Unofficial, curated summary of public product-category information. "
    "Not affiliated with or endorsed by Keysight Technologies. "
    "keysight.com could not be crawled (bot protection), so this is not scraped content."
)

SOLUTIONS_URL = "https://www.keysight.com/us/en/solutions.html"
INDUSTRIES_URL = "https://www.keysight.com/us/en/industries.html"

# area -> list of topically-tight paragraphs
CORPUS: dict[str, list[str]] = {
    "High-speed digital & optical test": [
        "High-speed digital and optical test covers the validation of optical "
        "transceivers and the electrical lanes that feed them. As data-centre "
        "interconnects move from 400G to 800G and 1.6T, engineers must verify "
        "transmitter and receiver performance at per-lane rates above 100 Gbps, "
        "which requires high-bandwidth real-time oscilloscopes, bit error ratio "
        "testers, and optical modulation analysers.",
        "Silicon photonics and co-packaged optics move the optical engine next to "
        "the switch ASIC. This changes the test problem: wafer-level and "
        "package-level optical probing become necessary, and electro-optic "
        "characterisation must happen earlier in the design cycle. Companies "
        "announcing silicon photonics programmes or photonic integrated circuit "
        "development typically need optical component and transceiver test capability.",
        "Typical buying triggers in this area include a move to a new optical "
        "standard, a first tape-out of a photonic integrated circuit, building an "
        "optical characterisation lab, or hiring engineers for coherent optics and "
        "transceiver validation roles.",
    ],
    "Digital & protocol test": [
        "Digital and protocol test addresses the compliance and debug of "
        "high-speed serial buses. PCI Express generations 6.0 and 7.0, DDR5 and "
        "DDR6 memory, USB4, and the UCIe die-to-die interface each publish "
        "electrical and protocol compliance suites that a design must pass before "
        "it can claim interoperability.",
        "Signal integrity work at these rates depends on protocol analysers, "
        "exercisers, high-bandwidth oscilloscopes with equalisation, and "
        "compliance test software that automates the standard's required "
        "measurements. SerDes validation in particular needs jitter decomposition "
        "and receiver stress testing.",
        "Chiplet-based designs make die-to-die interfaces a first-class test "
        "problem. Organisations adopting UCIe or building multi-die packages "
        "usually stand up new protocol validation capability. Hiring signal "
        "integrity engineers or protocol validation engineers is a strong "
        "indicator of activity in this area.",
    ],
    "Wireless test": [
        "Wireless test spans device, base-station, and component validation for "
        "cellular and short-range radio standards. 5G NR introduced both "
        "sub-6 GHz and millimetre-wave operation, and 6G research extends "
        "measurement requirements to still higher frequencies and wider bandwidths.",
        "Millimetre-wave designs frequently cannot be tested with cabled "
        "connections, so over-the-air measurement in an OTA chamber becomes "
        "necessary. Beamforming and massive MIMO arrays require testing many "
        "spatial streams, which drives demand for multi-channel signal generators "
        "and analysers.",
        "RF front-end module development, base-station deployment programmes, and "
        "any 6G research initiative are common triggers. Job postings for RF "
        "engineers, over-the-air test engineers, or wireless compliance engineers "
        "typically indicate an active wireless validation programme.",
    ],
    "Automotive & energy": [
        "Automotive and energy test covers electric-vehicle powertrains, battery "
        "systems, and advanced driver assistance sensors. Battery management "
        "system validation requires cell simulation and precise current and "
        "voltage measurement across long test cycles.",
        "EV powertrain work involves traction inverters and onboard chargers, "
        "where efficiency and thermal behaviour must be characterised under load. "
        "Charging interoperability testing against standards such as CCS verifies "
        "that a vehicle and a charger negotiate correctly.",
        "ADAS radar sensors operating in the 77 GHz band need radar target "
        "simulation to validate object detection without physical test tracks. "
        "Companies announcing new EV platforms, battery plants, or ADAS programmes "
        "commonly expand automotive test capacity, and hire battery test or "
        "vehicle validation engineers.",
    ],
    "Aerospace & defense": [
        "Aerospace and defence test covers radar, electronic warfare, satellite "
        "communications, and spectrum monitoring. Radar development requires wide "
        "bandwidth signal generation and analysis, plus target simulation to "
        "exercise a system without flight testing.",
        "Electronic warfare work involves generating and analysing complex, "
        "agile threat environments, which drives demand for wideband arbitrary "
        "waveform generators and real-time spectrum analysers. Phased-array "
        "antenna programmes add multi-channel calibration requirements.",
        "Satellite communications and GNSS programmes need link emulation and "
        "signal simulation. Defence primes and space companies announcing new "
        "programmes, or hiring RF, radar, or systems test engineers with clearance "
        "requirements, are typically expanding measurement capability.",
    ],
    "Quantum": [
        "Quantum test focuses on the control and readout electronics that sit "
        "between classical instrumentation and qubits. Superconducting qubit "
        "systems require precisely timed microwave pulse generation and low-noise "
        "readout, usually at cryogenic temperatures.",
        "Cryo-CMOS control electronics aim to move part of the control stack into "
        "the cold environment to reduce cabling. Characterising these devices "
        "requires measurement equipment that performs well at low signal levels "
        "and supports many synchronised channels.",
        "Quantum hardware startups and national laboratory programmes scaling "
        "qubit counts are common triggers, as is hiring for quantum control "
        "electronics or qubit readout engineering roles.",
    ],
    "Semiconductor test": [
        "Semiconductor test covers parametric measurement, device "
        "characterisation, and reliability work performed during and after wafer "
        "fabrication. Parametric test measures transistor-level electrical "
        "parameters across a wafer to monitor process health.",
        "Wafer-level reliability testing stresses devices to predict lifetime and "
        "identify failure mechanisms. Device characterisation supports model "
        "extraction for design teams, and needs precision source-measure "
        "capability across wide current and voltage ranges.",
        "A new fab, a new process node, a first tape-out, or a foundry capacity "
        "expansion all drive test equipment demand. Hiring for parametric test, "
        "yield analysis, or device characterisation roles signals an active "
        "semiconductor programme.",
    ],
    "Network & datacenter test": [
        "Network and data-centre test validates switching, routing, and network "
        "security equipment under realistic traffic. Test systems generate "
        "line-rate traffic across many ports to measure throughput, latency, and "
        "behaviour under congestion.",
        "As AI clusters grow, the interconnect fabric becomes a bottleneck, and "
        "operators validate congestion control and lossless Ethernet behaviour "
        "before deployment. Network security testing additionally replays attack "
        "traffic to measure a device's resilience.",
        "Building a new data centre, deploying an AI training cluster, or "
        "launching a networking product are typical triggers, alongside hiring "
        "network validation or performance test engineers.",
    ],
}


def corpus_documents() -> list[dict]:
    """Flatten the corpus into {text, url, title, solution_area} documents."""
    docs = []
    for area, paragraphs in CORPUS.items():
        for para in paragraphs:
            docs.append({
                "text": para,
                "url": SOLUTIONS_URL,
                "title": area,
                "solution_area": area,
            })
    return docs
