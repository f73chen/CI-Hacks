# Mentor notes, Dec 10

> Grace's notes from talking to mentors at the event on Dec 10. They record the mentors' advice, not team decisions. The mentors sheet isn't published online, so this file stays within the team.

## What the mentors said

- A mentor said Cohere's baseline for the diabetes task is an AUC of 0.65. The model and metrics behind it are pending organizers.
- When choosing additional predictors, consider AUC and also how well each one fits the clinical workflow. Which ones are easy and practical to gather when a clinician sits down with a patient?
- Think beyond the traditional chat interface.
  - Make it truly useful for patients and medical staff beyond chat.
  - The AI hides behind the product.
  - The UX is so seamless that you don't even see the AI anymore.
- For the Stage 2 app, put yourself in the shoes of a medical practitioner or patient.
  - They may not have the technical expertise or time.
  - Try to think about what they would need.
- With time series, don't leak future data that we're not supposed to know at the time.

### Pain points to address

Q: What are some pain points during patient-physician interaction that we can address?

Michaël Chassé's answer:

- If you come in with diabetes we don't know how you'll react to what the hospital does (e.g. food, medication).
- Clinicians care about dose, previous food, and other comorbidities.
- It takes a lot of time to truly know what's going on with the patient and the best way to treat them.
- Sometimes the prescription is wrong because the doctor doesn't know who the patient is.
- It would be good to have the AI help the clinician make the decisions (e.g. "be careful about this because the patient is at risk of low glucose").
- More information about how the patient might be affected would help inform the clinician. So would taking their medical history into account.

### Simple UI or lots of features

Q: When using a platform, what UI would you like to see? A simple UI or lots of features?

Grace's notes don't say who answered this one.

- Clinicians are busy and aren't there as IT people.
- They have no time to learn a complex system.
- A clinician must be able to use the product right out of the box without training.
- If there are too many steps, the clinician will just drop the tool (e.g. 1 or 2 steps is fine, but 10 is too many).
- If the clinician needs to answer questions, they'd get frustrated and just do it themselves.
- So simplest is best.
- The challenge is about the patient as well as the doctor.
- Doctors see the patient much less than nurses and caretakers do.
- Consider who the product is useful for (doctor, nurse, patient, or patient's family).

## Who to ask

Names and roles are from the mentors sheet handed out at the event. The sheet gives no contact details or office hours. T-CAIREM runs HDN. The last column is inferred from each role and matched to a question the team still has. It isn't from the mentors.

| Name | Role | Could help with (inferred) |
|---|---|---|
| Brian Ingalls | Professor, Applied Mathematics, University of Waterloo | The Stage 1 model |
| Houra Mahmoudzadeh | Founder, Health AI and Analytics Lab, University of Waterloo | The Stage 1 model and agent design |
| Mario Bitar | FDE, Cohere | Agent design and Cohere's API |
| Isshin Tian | FDE, Cohere | Agent design and Cohere's API |
| David Buckeridge | Professor, School of Population and Global Health, McGill University | Evidence for clinical impact |
| Michaël Chassé | Intensive Care Physician, CHUM | Inpatient medication decisions |
| James Alexander White | Cardiologist and Professor of Medicine, University of Calgary | Heart failure, Mrs. Gupta's admission diagnosis |
| Peter Gill | General Paediatrician and Scientist, SickKids Research Institute | Evidence for clinical impact |
| Surain Roberts | Scientific Lead, GEMINI, and Scientist, Unity Health Toronto | The GIM data and the label |
| Zoryana Salo | Operations Manager, T-CAIREM | HDN rules |
| January Adams | Data Governance and Quality Analyst, T-CAIREM | HDN rules and export, such as the minimum group size |
| Rutvik Solanki | Software Engineer, T-CAIREM | HDN export, such as file download |

No diabetes specialist is on the sheet.
