# Jev Logo Finder

## Algorithm

1. Load the original image and the official TypeSafe logo.
2. Divide the entire image into boxes of 40 × 40 pixels.
3. Resize each box and the reference logo to 512 × 512 pixels.
4. Send the boxes to Jev in parallel, with up to 12 simultaneous requests, including the reference logo in each request.
5. Ask Jev to classify each box as **Yes, No, or Uncertain because the logo is incomplete.**
6. As each response arrives, immediately stop and return the box if its Yes probability exceeds **80%**.
7. Otherwise, once all responses are received, return all boxes with a Yes probability above **60%**, ranked from highest to lowest.
8. If no box qualifies, select only the boxes classified as Uncertain.
9. Shift each selected box's starting coordinates by ±1 pixel along both axes, generating four new boxes and excluding duplicates and invalid coordinates.
10. Repeat steps 3–9 until a match is found or no new boxes remain.
