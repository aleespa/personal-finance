# Gain/loss colours. These are the "good" and "critical" status steps, which
# keep at least 3:1 contrast on both light and dark chart surfaces, so the
# frontend can theme the chart without recolouring them.
POSITIVE = "#0ca30c"
NEGATIVE = "#d03b3b"

# Categorical palette (light-mode steps), validated for colour-blind safety in
# this order: keep the order, and never add a ninth colour. The frontend maps
# each slot to its dark-mode step (web/src/app/shared/chart-theme.ts), so the
# two lists must stay in sync.
CATEGORICAL = [
    "#2a78d6",  # blue
    "#eb6834",  # orange
    "#1baf7a",  # aqua
    "#eda100",  # yellow
    "#e87ba4",  # magenta
    "#008300",  # green
    "#6250d6",  # violet
    "#e34948",  # red
]

# Neutral for a folded "Other" group; reads on both themes.
OTHER = "#898781"

# Primary text colour, for a series that should read as "the total". The
# frontend swaps it for the dark-mode text colour.
INK = "#0b0b0b"

# One-hue sequential ramp (light-mode ends: low, high) for magnitudes such as
# counts. The frontend swaps in the dark-mode ends for traces marked
# meta="sequential".
SEQUENTIAL = ["#cde2fb", "#184f95"]
