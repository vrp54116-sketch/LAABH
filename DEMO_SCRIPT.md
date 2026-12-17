# LAABH 3-Minute Live Demo Script

Every step below has been verified live against the running application (`LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`, 47 real government schemes) at `http://127.0.0.1:3000/`.

---

## 0:00 – 0:30 | Problem & Architecture Overview (Welcome Screen)

- **Show**: `http://127.0.0.1:3000/` in desktop view.
- **Highlight**:
  - Clean Kilo-inspired dark workspace: left navigation rail showing `Official data · Local keyword retrieval`, private session controls (`Tab session`, zero persistent database or user tracking), and privacy reminder (`Leave out Aadhaar numbers, contact information and bank details`).
  - Point out the `Language` switcher (`English`, `हिन्दी`, `Hinglish`) — switch briefly to `हिन्दी` and back to `English` to show instant UI localization without reloading or losing state.

## 0:30 – 1:30 | Broad Hinglish College Query, Clarification & Answer Correction

- **Type**: `Mujhe college ki fees bharne mein dikkat ho rahi hai.` and press **Search**.
- **Show**:
  - Immediate deterministic clarification: `24 matching schemes` initially, asking **Which college expense do you need help with?** (`Tuition / exam fees`, `Hostel / mess / living`, `Both tuition and living`) with keyboard shortcut badges `1`, `2`, `3`, `Why this question?`, `Not sure`, and `View results now`.
  - Click **`1` Tuition / exam fees** -> narrows to **19** schemes and asks **Which state or union territory is your permanent residence?**
  - Select **`Maharashtra`** -> narrows to **3** schemes (all non-Maharashtra state schemes are excluded cleanly, leaving only Maharashtra + eligible central schemes).
  - Select **`EBC (Economically Backward Class)`** -> asks **What is your family's annual income?**
  - Select **`Up to Rs 1,00,000`** -> displays **Your shortlist is ready** (`3` matching schemes, top match: **Rajarshi Chhatrapati Shahu Maharaj Education Fee Scholarship Scheme**).
- **Show live backtracking / Edit**:
  - Click **Edit** on `Social category` and change `EBC` to `SC` -> verify shortlist immediately recomputes (Rajarshi Shahu EBC/EWS/SEBC scheme is excluded). Switch back to `EBC` to restore it.

## 1:30 – 2:20 | Eligibility Transparency, Official Evidence & Document Checklist

- **In the right-hand `Matches and documents` pane**:
  - Expand **Search details · Official evidence** on **Rajarshi Chhatrapati Shahu Maharaj Education Fee Scholarship Scheme**:
    - Show **Eligibility · App guidance** (`Potential match`, 3 `Met` conditions: `Permanent residence`, `Social category`, `Family annual income`), `Application window · Open`, and clickable official evidence (`https://dte.maharashtra.gov.in/...`) + **Official application** link (`https://mahadbt.maharashtra.gov.in/`).
    - Toggle **Maharashtra Domicile Certificate** and **Family Annual Income Certificate (<= Rs 8,00,000)** in **Active Document Requirements**: show live readiness update (`0 / 2 held` -> `1 / 2 held` -> `2 / 2 held`) and **Action summary** updating from `Some required documents still needed` to `All required documents held`.
  - Contrast with a scheme without parsed documents (e.g. **Prime Minister's Scholarship Scheme For CAPF**): show `Official review needed` and the honest notice that no structured checklist is parsed yet.

## 2:20 – 3:00 | Multilingual Hindi Query, Domicile vs Study Separation & Honest No-Match

- **Click `+ New search`**.
- **Test Hindi Devanagari**: Switch language to `हिन्दी` and search `मुझे पढ़ाई के लिए आर्थिक सहायता चाहिए।` -> retrieves `10` education schemes across English/Hindi records and asks permanent residence in Devanagari.
- **Test Domicile vs Study**: Search `Main Rajasthan se hoon lekin Maharashtra mein padh raha hoon.` -> shows `Rajasthan` suggested for permanent residence (never conflating Maharashtra study location with domicile).
- **Test Honest No-Match**: Search `What is the capital of France?` or `I need financial help for medical treatment.` -> returns `0` matches (`No matching schemes`) with zero hallucinated recommendations.
