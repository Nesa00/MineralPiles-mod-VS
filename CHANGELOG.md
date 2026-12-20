# Changelog

All notable changes to **Mineral Piles** will be documented in this file.

## Contents

| Version | Date |
| :--- | :--- |
| [1.1.0](#110---2026-12-20) | 2026-12-20 |
| [1.0.1](#101---2026-11-26) | 2026-11-26 |
| [1.0.0](#100---2026-11-24) | 2026-11-24 |

---

## [1.1.0] - 2026-12-20

### Added
- **Infinite Vertical Stacking:** Full mineral piles can now be stacked upward indefinitely on top of each other.
- **Gravity:** Piles are now affected by gravity—breaking the supporting block underneath causes the pile(s) above to collapse.

### Known Issues
- **High Memory Usage:** Because every individual mineral chunk is rendered in full 3D, placing large amounts of piles in one area is resource-heavy and can eventually run out of memory. A more optimized fix is planned for a future update!

## [1.0.1] - 2026-11-26

### Fixed
- Switched `.zip` packaging from PowerShell to 7-Zip (`7z`) for Linux compatibility.

## [1.0.0] - 2026-11-24

### Added
- Initial release.
- Ground-storage stacking support with a **64-item** pile capacity arranged in 4 layers of 4 rows by 4 columns, with each item randomly rotated using a seed-based Python generator (and automatic layer scaling for taller chunks like Alum).
- Uses standard vanilla controls for adding to and taking from piles (1 item at a time, or bulk stacks with Sneak).
- Support for 17 ungraded minerals and crystals: Clear Quartz, Normal Quartz, Rose Quartz, Smoky Quartz, Amethyst, Alum, Borax, Cinnabar, Corundum, Fluorite, Graphite, Kernite, Olivine, Phosphorite, Rough Lapis Lazuli, Sulfur, and Sylvite.