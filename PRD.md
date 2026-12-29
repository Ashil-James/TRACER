# Product Requirements Document (PRD)

**Project Name:** TRACER (Temporal Retrieval and Analysis of CCTV Evidence for Investigation & Reasoning)  
**Version:** 1.1  
**Status:** Draft  
**Target Audience:** Product, Design, Engineering, and Stakeholders  

---

## 1. Executive Summary & Problem Statement

### 1.1 The Problem
CCTV networks record 24/7 across multiple cameras, generating massive volumes of passive video footage. When an incident occurs—such as a theft, unauthorized entry, loitering, or a missing item—investigators, security guards, and business owners must manually rewind and watch hours of video. Existing systems fall short because:
* **Manual Review is Slow & Error-Prone:** Finding a 10-second event across hours of footage is tedious, leading to fatigue and missed evidence.
* **Rigid Detection Tools:** Traditional motion detectors and fixed object-class alerts cannot understand complex actions, fine-grained attributes (like clothing color or carried items), or flexible questions.
* **Unverified Results:** Basic visual search tools often miss temporal, action, or cross-camera context—returning visually similar clips without actually confirming whether the requested event occurred.
* **High Barrier to Entry:** Traditional Video Management Systems (VMS) require specialized technical training to operate.

### 1.2 The Solution
**TRACER** transforms passive CCTV recordings into an intelligent, searchable system—acting as a **"Google Search for your physical world."** 

Instead of scrubbing through timelines, any non-technical user can ask everyday natural language questions (e.g., *"Show me the man in the green shirt"*, *"When was the red bag taken?"*, or *"Who entered the restricted zone after 8 PM?"*). TRACER responds with a clear, plain-English answer **grounded in actual video evidence**, complete with verified video clips, exact timestamps, and camera/zone context.

---

## 2. Goals & Success Metrics (KPIs)

| Category | Metric | Target (MVP) |
| :--- | :--- | :--- |
| **Efficiency** | Mean Time to Find (MTTF) an incident | $< 30$ seconds (down from hours) |
| **Accuracy** | Evidence-Grounded Answer Accuracy (verified clip matches query) | $\ge 85\%$ |
| **Performance** | Search Query Response Time | $< 3$ seconds |
| **Usability** | Time to First Successful Search (for a new, non-technical user) | $< 2$ minutes without a manual |
| **Reliability** | Video Indexing Uptime | $99.5\%$ |

---

## 3. Target Audience & User Personas

### Persona 1: The Frontline Security Guard ("Raj")
* **Tech Savviness:** Low. Comfortable with WhatsApp and Google Search, struggles with complex enterprise software.
* **Goal:** Quickly verify what happened during a shift change or investigate a reported theft before the suspect leaves the area.
* **Pain Point:** Gets eye strain watching fast-forwarded footage on split screens; often misses the exact moment an event occurs.

### Persona 2: The Small Business Owner ("Sarah")
* **Tech Savviness:** Moderate. Uses a smartphone and laptop daily to run her retail store.
* **Goal:** Check when a supplier dropped off boxes, verify store opening times, or find footage of a shoplifter to hand over to the police.
* **Pain Point:** Doesn't have time to sit in the back office reviewing tapes; wants to ask plain-English questions and get immediate answers.

### Persona 3: The Facility / Operations Investigator ("David")
* **Tech Savviness:** Moderate to High. Manages multiple cameras across a warehouse, campus, or office building.
* **Goal:** Investigate incidents across multiple zones, count foot traffic or entries during specific hours, and export verified video evidence for HR, police, or insurance.
* **Pain Point:** Piecing together a timeline across multiple cameras takes hours of manual work.

---

## 4. Core Features & Functional Requirements

### 4.1 Video Ingestion & Activity Indexing
* **FR-1.1 Flexible Video Input:** Support for uploading recorded CCTV files (`.mp4`, `.mkv`, `.avi`, `.mov`) in the MVP, with live multi-camera feed support in Phase 2.
* **FR-1.2 Smart Activity Focus:** The system automatically ignores empty, static footage and focuses on indexing meaningful activity and discrete events (e.g., entries, exits, loitering, restricted-area access, and general movement).
* **FR-1.3 Rich Event Understanding:** For every meaningful event, the system captures fine-grained visual details—such as clothing, colors, carried objects, relative positions, and actions—so users are not limited to rigid, pre-defined categories.
* **FR-1.4 Indexing Status Indicator:** Clear, jargon-free progress indicators (e.g., *"Analyzing footage... 80% ready to search"*).

### 4.2 Natural Language Query Engine
The core of TRACER is its ability to answer a wide variety of plain-English questions effortlessly:
* **FR-2.1 Attribute & Appearance Queries:** Finding people, vehicles, or items by detailed visual description (e.g., *"Man wearing a dark jacket carrying a red bag"*, *"White delivery van"*).
* **FR-2.2 Action & Event Queries:** Identifying specific behaviors or incidents (e.g., *"When was the red bag taken?"*, *"Anyone loitering near the main gate"*, *"Someone entering the restricted area"*).
* **FR-2.3 Analytical & Counting Queries:** Answering quantitative questions over time and zones (e.g., *"How many people entered the back door between 8 PM and 10 PM?"*).
* **FR-2.4 Temporal & Spatial Queries:** Naturally understanding dates, times, camera names, and named zones (e.g., *"Activity near the cash register yesterday morning"*).
* **FR-2.5 Evidence Verification:** Before presenting results, the system verifies that the retrieved footage genuinely answers the user's question, reducing false positives.
* **FR-2.6 Typo & Synonym Tolerance:** Automatically handles misspellings (*"gren shrt"*) and everyday synonyms (*"backpack"* vs. *"bag"*, *"car"* vs. *"sedan"*).
* **FR-2.7 Conversational Follow-ups (Phase 2):** Allows users to refine or continue an investigation naturally (e.g., *"Show me where that same person went next"*).

### 4.3 Non-Technical User Interface (UI/UX)
* **FR-3.1 Search-First Homepage:** A clean, Google-like central search bar with zero clutter or technical jargon.
* **FR-3.2 Guided Search Prompts:** Clickable example chips below the search bar (e.g., *"People at the entrance"*, *"Activity after 8 PM"*, *"Vehicles arriving"*) so first-time users immediately know what they can ask.
* **FR-3.3 Direct Answer + Evidence Cards:** Every search returns:
  * A concise, plain-English **direct answer** summarizing what was found (e.g., *"Found 2 matching events near the Main Entrance between 2:10 PM and 2:15 PM"*).
  * A visual grid of **evidence cards** showing a keyframe thumbnail, exact timestamp, camera/zone name, and a plain-English description of the event.
  * Instant hover-to-preview playback.
* **FR-3.4 Context-Aware Video Player:** Clicking an evidence card jumps directly to 5 seconds *before* the detected event so the user has full context.
* **FR-3.5 One-Click Evidence Export:** A simple **"Download Clip"** button that exports a short (or user-trimmed) MP4 clip with a burned-in timestamp and camera label for police or insurance use.

### 4.4 Simple Optional Filters
* Clean, optional dropdowns next to the search bar for **Date/Time Range** (*Today, Yesterday, Last 7 Days, Custom*) and **Camera / Zone** (*All Cameras, Front Door, Parking Lot*).

---

## 5. Non-Functional Requirements (NFRs)

* **Usability:** Any non-technical user must be able to ask a question, verify the video evidence, and download a clip without reading documentation. Avoid all technical jargon in the UI.
* **Performance:** Natural language queries must return verified answers and ranked video clips in under 3 seconds.
* **Efficiency:** The system should avoid wasting processing power on empty, static video frames, focusing resources only on active events.
* **Cross-Device Compatibility:** Fully responsive web application supporting desktop browsers (Chrome, Edge, Safari) and mobile/tablet browsers.

---

