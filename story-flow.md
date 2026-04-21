# Magic Story Studio — Story Logic Flow

This file shows the **if-then-then** style behaviour the studio uses for its programming blocks and story playback. Use it as context when designing new stories or extending the studio.

## How a Story Plays

```mermaid
flowchart TD
    Start([▶ Press PLAY]) --> LoadFirst[Show Page 1 on stage]
    LoadFirst --> HasBlocks{Are there<br/>magic blocks?}
    HasBlocks -->|No| AutoFlip[Auto-flip every 2.5 sec]
    AutoFlip --> LastPage{Last page?}
    LastPage -->|No| AutoFlip
    LastPage -->|Yes| End([🌟 The End])
    HasBlocks -->|Yes| ReadBlock[Read next block]
    ReadBlock --> WhichBlock{Which block?}

    WhichBlock -->|💬 Say| ShowSpeech[Show speech bubble]
    ShowSpeech --> Wait2[Wait 2 sec] --> NextBlock

    WhichBlock -->|⏳ Wait| WaitN[Wait N seconds] --> NextBlock

    WhichBlock -->|📖 Turn Page| FlipNext[Flip to next page] --> NextBlock

    WhichBlock -->|🔁 Repeat N| RepeatLoop[Run next block N times] --> NextBlock

    WhichBlock -->|❓ If happy| CheckMood{Is character<br/>happy?}
    CheckMood -->|Yes| SayHappy[Say happy text]
    CheckMood -->|No| SkipHappy[Skip]
    SayHappy --> NextBlock
    SkipHappy --> NextBlock

    WhichBlock -->|🔊 Sound| BeepBoop[Play sound] --> NextBlock

    WhichBlock -->|👁️/🙈 Show/Hide| Brightness[Change brightness] --> NextBlock

    NextBlock{More blocks?}
    NextBlock -->|Yes| ReadBlock
    NextBlock -->|No| End

    style Start fill:#ffd93d,stroke:#2d2a4a,stroke-width:3px
    style End fill:#6bcf7f,stroke:#2d2a4a,stroke-width:3px
    style HasBlocks fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style WhichBlock fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style CheckMood fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style LastPage fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style NextBlock fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
```

## How a Meaningful Story Branches

A "story with meaning" follows the same if-then-then pattern: a character meets a choice, makes it, and the choice leads to another choice. The studio's blocks let kids build this directly.

```mermaid
flowchart TD
    Begin([📖 Once upon a time...]) --> CharAppear[A character appears]
    CharAppear --> Q1{Does she meet<br/>a friend?}
    Q1 -->|Yes| Greet[She says hello 💬]
    Q1 -->|No| Wander[She wanders 🚶]
    Wander --> Q1

    Greet --> Q2{Does the friend<br/>smile back?}
    Q2 -->|Yes| Happy[They are happy together 😊]
    Q2 -->|No| Try[She tries to make them laugh 🤡]

    Try --> Q3{Did it work?}
    Q3 -->|Yes| Happy
    Q3 -->|No| Sad[She sits quietly 😔]

    Sad --> Q4{Does someone<br/>come to help?}
    Q4 -->|Yes| Comfort[They share a hug ❤️]
    Q4 -->|No| Brave[She finds strength inside 💪]

    Comfort --> Lesson[Lesson: friends help us]
    Brave --> Lesson2[Lesson: we are stronger than we think]
    Happy --> Adventure{Go on an<br/>adventure?}

    Adventure -->|Yes| Forest[Walk to magical forest 🌳]
    Adventure -->|No| HomeRead[Stay home and read 📚]

    Forest --> Lesson3[Lesson: bravery]
    HomeRead --> Lesson4[Lesson: imagination is its own adventure]

    Lesson --> TheEnd([✨ The End])
    Lesson2 --> TheEnd
    Lesson3 --> TheEnd
    Lesson4 --> TheEnd

    style Begin fill:#ffd93d,stroke:#2d2a4a,stroke-width:3px
    style TheEnd fill:#6bcf7f,stroke:#2d2a4a,stroke-width:3px
    style Q1 fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style Q2 fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style Q3 fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style Q4 fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
    style Adventure fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
```

## How Saving Works

```mermaid
flowchart LR
    Click([💾 Click Save]) --> HasId{Story has<br/>an id?}
    HasId -->|No| MakeId[Create new id] --> WriteLocal
    HasId -->|Yes| ReplaceOld[Replace old version] --> WriteLocal
    WriteLocal[Write to localStorage] --> Gallery([🖼️ Appears in Gallery])
    style Click fill:#ffd93d,stroke:#2d2a4a,stroke-width:3px
    style Gallery fill:#6bcf7f,stroke:#2d2a4a,stroke-width:3px
    style HasId fill:#ff6b9d,stroke:#2d2a4a,stroke-width:2px,color:#fff
```
