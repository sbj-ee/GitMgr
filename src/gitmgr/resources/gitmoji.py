"""Gitmoji data for commit message emoji prefixes."""

from __future__ import annotations

# Flat list of all gitmoji: (emoji, code, description)
GITMOJI = [
    # Features
    ("✨", ":sparkles:", "Introduce new features"),
    ("🎉", ":tada:", "Begin a project"),
    ("🚀", ":rocket:", "Deploy stuff"),

    # Bug Fixes
    ("🐛", ":bug:", "Fix a bug"),
    ("🚑", ":ambulance:", "Critical hotfix"),
    ("🩹", ":adhesive_bandage:", "Simple fix for a non-critical issue"),

    # Improvements
    ("♻️", ":recycle:", "Refactor code"),
    ("⚡", ":zap:", "Improve performance"),
    ("🎨", ":art:", "Improve structure/format of the code"),
    ("🔥", ":fire:", "Remove code or files"),
    ("🏗️", ":building_construction:", "Make architectural changes"),

    # Dependencies
    ("➕", ":heavy_plus_sign:", "Add a dependency"),
    ("➖", ":heavy_minus_sign:", "Remove a dependency"),
    ("⬆️", ":arrow_up:", "Upgrade dependencies"),
    ("⬇️", ":arrow_down:", "Downgrade dependencies"),
    ("📌", ":pushpin:", "Pin dependencies to specific versions"),

    # Documentation
    ("📝", ":memo:", "Add or update documentation"),
    ("💡", ":bulb:", "Add or update comments in source code"),

    # Testing
    ("✅", ":white_check_mark:", "Add, update, or pass tests"),
    ("🧪", ":test_tube:", "Add a failing test"),

    # CI/Config
    ("👷", ":construction_worker:", "Add or update CI build system"),
    ("🔧", ":wrench:", "Add or update configuration files"),
    ("📦", ":package:", "Add or update compiled files or packages"),
    ("💚", ":green_heart:", "Fix CI Build"),

    # Security
    ("🔒", ":lock:", "Fix security or privacy issues"),
    ("🔐", ":closed_lock_with_key:", "Add or update secrets"),

    # UI/Style
    ("💄", ":lipstick:", "Add or update the UI and style files"),
    ("🌐", ":globe_with_meridians:", "Internationalization and localization"),
    ("♿", ":wheelchair:", "Improve accessibility"),
    ("📱", ":iphone:", "Work on responsive design"),

    # Types
    ("🏷️", ":label:", "Add or update types"),
    ("🗃️", ":card_file_box:", "Perform database related changes"),

    # Version/Release
    ("🔖", ":bookmark:", "Release / Version tags"),
    ("🚚", ":truck:", "Move or rename resources"),

    # Work in progress
    ("🚧", ":construction:", "Work in progress"),

    # Merge/Revert
    ("🔀", ":twisted_rightwards_arrows:", "Merge branches"),
    ("⏪", ":rewind:", "Revert changes"),

    # Assets
    ("🍱", ":bento:", "Add or update assets"),
    ("📸", ":camera_flash:", "Add or update snapshots"),

    # Gitignore
    ("🙈", ":see_no_evil:", "Add or update a .gitignore file"),

    # Logging
    ("🔊", ":loud_sound:", "Add or update logs"),
    ("🔇", ":mute:", "Remove logs"),

    # Deprecation
    ("🗑️", ":wastebasket:", "Deprecate code that needs to be cleaned up"),

    # Error Handling
    ("🥅", ":goal_net:", "Catch errors"),

    # Text/Literals
    ("💬", ":speech_balloon:", "Add or update text and literals"),

    # Mocking
    ("🤡", ":clown_face:", "Mock things"),

    # Easter Eggs
    ("🥚", ":egg:", "Add or update an easter egg"),

    # Infrastructure
    ("🧱", ":bricks:", "Infrastructure related changes"),

    # License
    ("📄", ":page_facing_up:", "Add or update license"),

    # Breaking Changes
    ("💥", ":boom:", "Introduce breaking changes"),

    # Code Review
    ("👌", ":ok_hand:", "Update code due to code review changes"),

    # Accessibility
    ("♿", ":wheelchair:", "Improve accessibility"),

    # SEO
    ("🔍", ":mag:", "Improve SEO"),

    # Kubernetes
    ("☸️", ":wheel_of_dharma:", "Work about Kubernetes"),

    # Animation
    ("💫", ":dizzy:", "Add or update animations and transitions"),
]

# Organized by category for the picker UI
GITMOJI_CATEGORIES = {
    "Features": [
        ("✨", ":sparkles:", "Introduce new features"),
        ("🎉", ":tada:", "Begin a project"),
        ("🚀", ":rocket:", "Deploy stuff"),
    ],
    "Bug Fixes": [
        ("🐛", ":bug:", "Fix a bug"),
        ("🚑", ":ambulance:", "Critical hotfix"),
        ("🩹", ":adhesive_bandage:", "Simple fix for a non-critical issue"),
    ],
    "Improvements": [
        ("♻️", ":recycle:", "Refactor code"),
        ("⚡", ":zap:", "Improve performance"),
        ("🎨", ":art:", "Improve structure/format of the code"),
        ("🔥", ":fire:", "Remove code or files"),
        ("🏗️", ":building_construction:", "Make architectural changes"),
    ],
    "Dependencies": [
        ("➕", ":heavy_plus_sign:", "Add a dependency"),
        ("➖", ":heavy_minus_sign:", "Remove a dependency"),
        ("⬆️", ":arrow_up:", "Upgrade dependencies"),
        ("⬇️", ":arrow_down:", "Downgrade dependencies"),
        ("📌", ":pushpin:", "Pin dependencies to specific versions"),
    ],
    "Documentation": [
        ("📝", ":memo:", "Add or update documentation"),
        ("💡", ":bulb:", "Add or update comments in source code"),
    ],
    "Testing": [
        ("✅", ":white_check_mark:", "Add, update, or pass tests"),
        ("🧪", ":test_tube:", "Add a failing test"),
    ],
    "CI/Config": [
        ("👷", ":construction_worker:", "Add or update CI build system"),
        ("🔧", ":wrench:", "Add or update configuration files"),
        ("📦", ":package:", "Add or update compiled files or packages"),
        ("💚", ":green_heart:", "Fix CI Build"),
    ],
    "Security": [
        ("🔒", ":lock:", "Fix security or privacy issues"),
        ("🔐", ":closed_lock_with_key:", "Add or update secrets"),
    ],
    "UI/Style": [
        ("💄", ":lipstick:", "Add or update the UI and style files"),
        ("🌐", ":globe_with_meridians:", "Internationalization and localization"),
        ("♿", ":wheelchair:", "Improve accessibility"),
        ("📱", ":iphone:", "Work on responsive design"),
    ],
    "Types/Data": [
        ("🏷️", ":label:", "Add or update types"),
        ("🗃️", ":card_file_box:", "Perform database related changes"),
    ],
    "Version/Release": [
        ("🔖", ":bookmark:", "Release / Version tags"),
        ("🚚", ":truck:", "Move or rename resources"),
    ],
    "Work in Progress": [
        ("🚧", ":construction:", "Work in progress"),
    ],
    "Merge/Revert": [
        ("🔀", ":twisted_rightwards_arrows:", "Merge branches"),
        ("⏪", ":rewind:", "Revert changes"),
    ],
    "Other": [
        ("🍱", ":bento:", "Add or update assets"),
        ("📸", ":camera_flash:", "Add or update snapshots"),
        ("🙈", ":see_no_evil:", "Add or update a .gitignore file"),
        ("🔊", ":loud_sound:", "Add or update logs"),
        ("🔇", ":mute:", "Remove logs"),
        ("🗑️", ":wastebasket:", "Deprecate code that needs to be cleaned up"),
        ("🥅", ":goal_net:", "Catch errors"),
        ("💬", ":speech_balloon:", "Add or update text and literals"),
        ("🤡", ":clown_face:", "Mock things"),
        ("🥚", ":egg:", "Add or update an easter egg"),
        ("🧱", ":bricks:", "Infrastructure related changes"),
        ("📄", ":page_facing_up:", "Add or update license"),
        ("💥", ":boom:", "Introduce breaking changes"),
        ("👌", ":ok_hand:", "Update code due to code review changes"),
        ("🔍", ":mag:", "Improve SEO"),
        ("☸️", ":wheel_of_dharma:", "Work about Kubernetes"),
        ("💫", ":dizzy:", "Add or update animations and transitions"),
    ],
}
