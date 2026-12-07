# Copyright and distribution of the ChordMusic Songbook

*A plain-English briefing for Mark, 7 December 2026. This is not legal advice. It summarises current UK, US and EU law as checked on the web today, and flags where the answer is genuinely uncertain.*

## The short version

1. **UK law applies to you, wherever the site is hosted.** You live in the UK and make the copies here (on your PC, in your build, when you push). Putting the files on a US server (GitHub) does not move that act out of the UK.
2. **"Public domain in the US" is not the same as "public domain in the UK".** The US counts from publication (95 years for old songs). The UK counts from the death of the last writer (life + 70). The UVA anthology is a US source, so it tells you about the US only.
3. **For the ~21 flagged songs, the safe course is to take them out of the public site and repo.** There is a real legal argument that some of them are free in the UK too (see "The country-of-origin twist" below), but it depends on publishing facts you can't cheaply prove. Twenty-one songs out of 331 is a small price for not having to argue it.
4. **Chords alone are not the problem; lyrics and melody are.** A chord chart that prints the words copies the lyrics, which are a protected literary work.
5. **Geoblocking doesn't fix this.** GitHub Pages can't geoblock, the repo itself is public worldwide, and blocking UK visitors does nothing about the copies you make in the UK.

## 1. Which law applies

Copyright is territorial: each country applies its own law to acts done in that country. For the songbook there are three places where acts happen.

| Where | What happens there | Whose law |
|---|---|---|
| **You (UK)** | You copy songs, build the site and zip, and push them to GitHub | **UK** (Copyright, Designs and Patents Act 1988, "CDPA") |
| **GitHub (US)** | GitHub stores and serves the files | **US** law governs GitHub; GitHub acts on US DMCA notices |
| **Visitors (anywhere)** | They view and download songs | The law of the visitor's country; a site open to and used by people in a country can be treated as communicating to the public there |

In practice: a UK rights holder can act against **you** in the UK, a US rights holder can get the content taken down by **GitHub** under the DMCA, and rights holders elsewhere could in theory complain under their own law, though for a free, non-commercial hobby site the realistic route for all of them is a takedown notice to GitHub.

## 2. What in a song is protected

A song is usually several works, each with its own copyright:

- **Lyrics** are a literary work.
- **Melody (the music)** is a musical work.
- **Chord progressions** on their own are generally treated as common musical building blocks and very rarely protected. Chord names above someone else's words still copy the words.
- **Arrangements, transcriptions and new editions** can have their own fresh copyright if they involve real creative choices. The UK IPO's guidance gives the example of new editions of Beethoven. The UVA anthology waives its own rights in its transcriptions (CC0), so its arrangement layer is not a problem. CC0 cannot waive the original writers' rights, which is why US-only public domain matters.
- **Sound recordings** have their own separate rights; not relevant to the songbook, which ships text and charts.

Since UK 2013 rules, a song whose words and music were written to be used together is a "work of co-authorship": the lyrics and music both last until **70 years after the death of the last surviving writer** (lyricist or composer).

## 3. How long protection lasts

| Place | Rule for old songs | Free today (Dec 2026) | Free from 1 Jan 2027 |
|---|---|---|---|
| **US** | Published before 1978: 95 years from publication (if notice and renewal formalities were met) | Published in **1930 or earlier** | adds 1931 |
| **UK** | Life of last writer + 70 years (end of calendar year) | All writers died in **1955 or earlier** | adds deaths in 1956 |
| **EU** | Life + 70, same as UK | All writers died in 1955 or earlier | adds 1956 |
| **Canada** | Life + 70 since 30 Dec 2022, not retroactive | All writers died in 1971 or earlier (later deaths get life + 70) | |
| **Australia** | Life + 70 since 2005, not retroactive | Died before 1955 | |
| **Most others** | Life + 50 or life + 70 (Mexico is life + 100) | Varies | |

US songs published 1931 to 1963 fell into the US public domain early only if the copyright was **not renewed**. That needs a renewal search, and big hits were usually renewed.

### The country-of-origin twist (why the 21 might be fine in the UK, and why I wouldn't rely on it)

UK law has a "rule of the shorter term" (CDPA s.12(6)): if a work's country of origin is not the UK and the author is not a UK national, the UK gives it **only as long as its home country does**. For a song first published in the US by an American writer, that is the US term, which for pre-1931 songs has already run out.

Two things cut against relying on that:

- **Pre-1996 savings.** Works that were in UK copyright on 31 December 1995 keep at least the term they had under the 1988 Act as it then stood, life + 50 (1995 Regulations, reg. 15). That alone keeps **Irving Berlin** (died 1989) protected in the UK until at least the end of **2039**, whatever the US says.
- **Simultaneous publication.** If a song was published in the UK within 30 days of its US release, the UK counts as its country of origin (CDPA s.15A) and it gets the full life + 70. US publishers in the early 1900s often published in the UK or Canada at the same time to get Berne protection, so you can't assume they didn't.

Applied to the flagged writers:

| Writer (died) | UK free if US-origin only | UK free if also published in UK at the time |
|---|---|---|
| W.C. Handy (1958) | Already free (life + 50 ran out in 2008) | 1 Jan 2029 |
| Spencer Williams (1965) | Already free (2015) | 1 Jan 2036 |
| Shelton Brooks (1975) | Already free (2025) | 1 Jan 2046 |
| Irving Berlin (1989) | **Not before 1 Jan 2040** | 1 Jan 2060 |

Co-writers on a particular song can push these dates later.

**EU:** the EU also has a shorter-term rule for non-EU works, with its own savings for terms already running in 1995. **Germany** does not apply it to US works because of an 1892 US–German treaty (Frankfurt appeal court, 2003), so all four writers are still protected there.

### The two songs doubtful in the US

- **I Hear a Rhapsody** (Fragos, Baker and Gasparre, 1940): US public domain only if the 1940 copyright wasn't renewed in 1967–68. It was a popular standard, so assume it was. Treat it as protected in the US until 2035 and in the UK until 70 years after the last of the three writers died.
- **Paper Doll** (Johnny S. Black, died 1936): the reverse case. In the UK, life + 70 ran out at the end of 2006. In the US it depends on when it was first published: sources disagree between 1922 and 1942. If 1942 and renewed, it is protected in the US until the end of 2037. Since GitHub is in the US, the US answer is the one that matters for hosting.

## 4. GitHub and the DMCA

GitHub follows the US DMCA process:

1. A rights holder sends a notice. GitHub publishes a redacted copy in its public `github/dmca` repo, with your repo named.
2. If the notice names specific files, you get about **1 business day** to remove or change them. If it names the whole repo, or you don't respond, the repo is disabled.
3. You can file a **counter-notice** if you believe the claim is wrong. The content comes back after 10 to 14 days unless the claimant sues.
4. Repeat infringers can have their accounts closed.

In practice: one valid notice means losing the files quickly and publicly, and possibly the whole site for a while. Since ChordMusic, the songbook and the app's site all live under your account, a repeat-infringer strike is the bigger risk than any single song.

## 5. Geoblocking options

| Option | Works? | Notes |
|---|---|---|
| GitHub Pages on its own | **No** | Pages has no country rules. |
| Cloudflare in front of a custom domain | Partly | A firewall rule on `ip.src.country` can block countries. The repo, raw files and `github.io` address stay open worldwide, VPNs get round it, and it adds a domain and setup. |
| A separate "US edition" in a separate repo | Partly | Fixes visitors but not your own copying in the UK, and it's more to maintain. |
| **Don't publish UK-protected songs** | **Yes** | Simple, and the same rule works everywhere. |

Geoblocking is designed for distributors who hold rights in some countries and not others. Here the problem starts with you in the UK, so blocking UK visitors doesn't solve it.

## 6. Recommendations

1. **Remove the 21 flagged songs** (Berlin, Handy, Brooks, Williams, I Hear a Rhapsody, Paper Doll) from the songbook and its builds now. If you want, keep them **privately** on your own PC for personal use, which is far lower risk than publishing them.
2. **Adopt a simple publishing rule** that works in the UK, the EU and the US together:
   - every writer (lyrics and music) died **71+ years ago** (1955 or earlier today, 1956 or earlier from 1 Jan 2027), **and**
   - it was first published in the US by **1930** (1931 from 1 Jan 2027), or it was never a US copyright (for example, a traditional song).
   Traditional and anonymous songs pass if the **version** you use (words and tune) isn't a modern arrangement.
3. **Record the evidence in each `song.json`**: writers with death years, first publication year, source (such as "UVA anthology, CC0"), and a computed `pd_uk` / `pd_us` flag. Add a build check that refuses a song that fails the rule. Then new imports can't slip through.
4. **Add a short rights page** to the site: what you believe is public domain and why, a contact for complaints, and a promise to remove anything promptly. A prompt, polite response heads off most problems before they reach a DMCA notice.
5. **Git history:** deleting the files leaves them in the repo's history. Cleaning history is tidier but rewrites the repo (force-push) and doesn't touch forks. For a hobby catalogue, removing from the live tree plus the rights page is a reasonable middle course. Rewrite history only if you get a complaint.
6. **Re-check each January:** about 1 more year of US songs and 1 more year of writer deaths become free each 1 January. W.C. Handy is free under every reading from 1 Jan 2029.
7. **If the songbook ever earns money or grows a lot,** get an hour of advice from a UK IP solicitor, or ask the Music Publishers Association.

## Sources

- [CDPA 1988 s.12, duration of copyright (legislation.gov.uk)](https://legislation.gov.uk/ukpga/1988/48/section/12)
- [CDPA 1988 s.15A, country of origin](https://legislation.gov.uk/ukpga/1988/48/section/15A)
- [Duration of Copyright and Rights in Performances Regulations 1995, Part III (savings)](https://www.legislation.gov.uk/uksi/1995/3297/part/III)
- [UK IPO: Copyright notice, duration of copyright](https://www.gov.uk/government/publications/copyright-notice-duration-of-copyright-term/copyright-notice-duration-of-copyright-term)
- [UK IPO: Copyright notice, printed music](https://assets.publishing.service.gov.uk/media/5a801e5140f0b623026919f9/Copyright_Notice_Printed_Music.pdf)
- [SI 2013/1782, term of co-written musical works](https://www.legislation.gov.uk/uksi/2013/1782/made)
- [Duke CSPD: Public Domain Day 2026 (1930 works)](https://web.law.duke.edu/cspd/publicdomainday/2026/)
- [Rule of the shorter term (Wikipedia), incl. Germany–US 1892 treaty](https://en.wikipedia.org/wiki/Rule_of_the_shorter_term)
- [Kluwer Copyright Blog: do US authors still only get life + 50 in the EU?](https://legalblogs.wolterskluwer.com/copyright-blog/do-most-us-authors-still-only-enjoy-a-copyright-term-of-life-plus-50-in-the-eu/)
- [GitHub DMCA takedown policy](https://docs.github.com/en/site-policy/content-removal-policies/dmca-takedown-policy)
- [Cloudflare: block traffic from specific countries](https://developers.cloudflare.com/waf/custom-rules/use-cases/block-traffic-from-specific-countries)
- [Paper Doll (Wikipedia)](https://en.wikipedia.org/wiki/Paper_Doll_(Mills_Brothers_song)), [I Hear a Rhapsody (Wikipedia)](https://www.wikipedia.org/wiki/I_Hear_a_Rhapsody)
