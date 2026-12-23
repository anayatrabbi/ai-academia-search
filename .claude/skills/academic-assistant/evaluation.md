# Checking fit

Judge from the official page and `profile/profile.md` only. First the gates, then the scores.

## Gates
Each gate is **PASS**, **FLAG** or **FAIL**. FLAG and FAIL need a note that quotes the rule and says what the student has.

| Gate | Look at | FAIL only when |
|---|---|---|
| `eligibility` | citizenship, degree level and subject, minimum grade, work years, age, earlier awards | a rule clearly excludes the student and they cannot change it in time |
| `timing` | deadline, test dates, graduation date, nominations | a required step can no longer be done before the deadline |
| `funding` | what is paid compared with the student's "Funding needed" | the student needs full funding and none can be combined with this option |

- **A missing test or document is a FLAG, not a FAIL**, if there is still time to get it. Say what and by when.
- **Silence is a FLAG.** If the page does not say whether the student's country can apply, write that and who to ask.
- **Never convert grades by feel.** Compare in the scale the page uses. For Germany `python tools/grade.py` gives an
  estimate, labelled as one. For other countries, FLAG it and tell the student to ask admissions.
- A FAIL is still shown to the student with the quoted rule. They may know something the profile does not.

## Look for the hidden extra step
Many students lose a scholarship on a second application they did not know about. Always check for:
- **nomination** by a home ministry, embassy or the student's university, often with an earlier deadline
- **two applications**: one for admission, one for the money
- **admission first**: the award opens only to people who already applied or were admitted
- **a professor's agreement** before applying (common for research degrees and assistantships)
- **certificates checked first** by a central office, which can take weeks

Record it as `extra_step`, in one plain sentence. If it has its own earlier date, record that as `act_by`. Example: a Swedish
scholarship closed on 24 February, but only for people who had applied for the master by 15 January.

## Scores
Each from 0 to 100. The tool calculates the total.

| Score | Weight | High means |
|---|---|---|
| `academic` | 30% | grades, subject background and tests are above what they ask |
| `funding` | 30% | tuition and living costs are covered, for the whole degree |
| `alignment` | 25% | subject, country and career goal match what the student wants |
| `feasibility` | 15% | enough time, few hard documents, low cost to apply |

Guide: 80 or more is clearly strong, 60 to 79 is good with small gaps, 40 to 59 is uncertain, below 40 is weak.

| Total | Label |
|---|---|
| 75+ | Strong match |
| 60 to 74 | Good match |
| 45 to 59 | Possible |
| 30 to 44 | Weak |
| below 30 | Poor |

**The score is a match with the student, not a chance of winning.** Say so. If the official site publishes how many
applied and how many won, quote that separately.

## Funding words
- `full`: tuition **and** a living allowance. List what is not covered (flights, insurance, visa, family).
- `partial`: some of either. `tuition_only`: no living money. `none`: self-funded.
- `unknown`: the official page does not say. Never write "fully funded" because a blog did.
- Compare the allowance with the living cost given by an official source. A "full" award can still leave a monthly gap.
