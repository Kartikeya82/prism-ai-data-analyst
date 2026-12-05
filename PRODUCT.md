# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React, Vite, TypeScript and Tailwind frontend; FastAPI backend; LangGraph orchestration.

## Users

Data-literate analysts who know SQL and statistics basics. They load a local dataset, ask a
question in plain English, and need the answer fast, with the evidence behind it.

## Product Purpose

An AI data analyst that returns validated results from local data, each with a method
citation. Success means the analyst can check an answer without leaving the screen.

## Positioning

Answers you can verify: the model picks from a fixed tool catalogue instead of generating
arbitrary code, statistical methods are chosen by explicit rules, and every answer carries
its method, code and validation indicator.

## Operating Context

A browser app running locally. Dataset columns on the left, workspace (results, tables,
charts) in the centre, chat on the right.

## Capabilities and Constraints

- Every response has: Finding, Method citation, Code block, Validation indicator.
- Data files stay on the user's machine; the schema and capped result rows go to the model
  providers.
- In Phase 1 the validation indicator means a safe query returned results. Independent
  verification arrives in Phase 2.

## Brand Commitments

Name: Prism. Visual direction chosen by the user: technical and minimal, a developer-oriented
data workspace. Dark theme (default) is charcoal and steel blue; light theme is forest green
on warm white.

## Evidence on Hand

Demo dataset `data/retail_sales.csv` (synthetic). No customers, testimonials or benchmarks.

## Product Principles

- Show the evidence next to the claim.
- Never imply more verification than was performed.
- Numbers are always visible beside any plain-language interpretation.

## Accessibility & Inclusion

WCAG AA. Light and dark themes.
