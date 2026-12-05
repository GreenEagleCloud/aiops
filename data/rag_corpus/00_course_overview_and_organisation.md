# Agentic AI Ops — Day 1: Intro, Setup and Org

Source: lecture slides "Agentic AI Ops — Engineering Agentic AI Systems Across the Full Operational Lifecycle", Ursula Maria Mayer (FHNW, HS 2026), Day 1.

### Agentic AI Ops

(Slide 1)

**Engineering Agentic AI Systems Across the Full Operational Lifecycle**

Ursula Maria Mayer, CEO & Founder, Sciform GmbH

HS 2026

### Agenda

(Slide 2)

1. From AI Agents to Agentic AI Systems
2. Tool use and MCP server
3. Agent teams, workflows and internal agent communication
4. Harness engineering, context engineering & knowledge bases
5. Runtimes & backend architecture
6. Deployment & scaling
7. Evaluation

(Slide 3)

### Ursula Maria Mayer

(Slide 4)

- 2021-now: AI Lecturer at in various CAS programs
- 2017: CEO & Founder Sciform GmbH, AI & (HPC & QML) Consultant and Entrepreneur
- 2015-2017: AI Consultant
- 2004-2014: Computational Science & HPC Researcher and Entrepreneur
- 2007: MSc. hons. in Computational Science, TUM (ranked first)
- 2005: MSc. ETH in Civil Engineering

CEO & Founder, Sciform GmbH

### Please do the initial setup before Dez 4th

(Slide 5)

- We will build a fully deployable Agentic AI System with UI
- Don’t worry, a large part of the Agentic AI System is already implemented
- Please clone the Python-project from Github: https://github.com/Sciform/agentic-ai-engine-hs-2026
- Follow the ReadMe.md to set everything up
- If the app is running locally, the Welcome-Agent should already be up and ready to chat with you 
- The Welcome-Agent can also help you to prepare further for the lecture.

### Please check your GCP budget alert !!!

(Slide 6)

### Current status of Agentic AI

(Slide 7)

- Agentic AI is still rapidly developing.
  - Google ADK was released in April 2025
- Google ADK v2 is evolving quickly, release cycles are often around 1–2 weeks.
- The ecosystem still has relatively little competition.
- Much of the market currently focuses on positioning, speed an extension to latest changes, while production quality is still catching up.
  - Release code can be buggy, and workarounds are often necessary (ADK built-in tools, Dynamic workflows, etc).
  - Some cloud services are still maturing (Vertex AI Memory Bank is built on top of a Vertex AI Agent Engine

### Current status of Agentic AI

(Slide 8)

- Standards such as MCP and A2A are still evolving and may change.
  - It is not guaranteed that these standards are fully or consistently implemented in the corresponding SDKs or agent frameworks
- Nevertheless, many companies had already started building enterprise agentic AI solutions by mid-2025, despite the still limited maturity of the ecosystem.

### Documentation in the Age of Agentic AI

(Slide 9)

- Agentic AI documentation is often
  - Either outdated
    - Outdated description of features
    - New features completely missing
  - Serves as a positioning statement
    - Suggested features are not implemented

**How to find out what is implemented and how it is working ?**

- Clone source code from Github (i.e. google-adk, a2a-sdk)
- Investigate source code together with Claude Code Ask Agent
- Setup your own Code Read Agent
- Double check the output of the Code Read Agent

### Exam modalities

(Slide 10)

- Project:
  - Please finalize all Hands-On task until Jan 3rd 2026
  - The project can be completed individually or in groups of two
  - The project is not graded
- Written exam:
  - Support papers: 2 DIN A4 one-sided
  - **Examined material: module slides and google-adk 2.14.1 and lib versions in pyproject.toml**
  - Duration: 20 min
  - Questions:
    - 50% multiple choice questions and 50% questions requiring written answers.
