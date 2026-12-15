"""Mirage CT–A ground route ending under the Palace exit platform."""
PATH = (
    (45.5, 59.2, 13.5), (40.75, 63.9, 14.2), (39.3, 73.1, 15.73),
    (40.7, 74.1, 15.73), (40.0, 77.6, 15.60), (41.5, 79.2, 15.50),
    (41.1, 81.7, 15.45), (46.2, 87.9, 15.43), (48.5, 88.8, 15.43),
    (49.1, 93.4, 15.67), (49.0, 95.7, 15.73), (47.3, 100.0, 15.73),
    (47.4, 102.3, 15.73),
)
HOLD = PATH[-1]
# From under Palace, keep the close A entry and the site centre in view.
LOOK = (53.32, 88.50, 17.00)

# The mesh risers on the CT stairs can stop a running avatar at z=14.31.
JUMP_ZONE = (35., 43.5, 64., 72.)

JUMP_TARGETS = (2, 3)
