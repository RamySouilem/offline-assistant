# How it works

The details behind the [README](../README.md): what I measured, and why things are the way they are.

## Choosing the library

[A few example questions](../src/assistant/route.py) of each kind are turned into vectors when the server starts. A new question goes to the kind it is closer to. This takes milliseconds, where asking the language model would take seconds, and it chose the expected library for 159 of 164 test questions. When the first library has nothing close to the question, Dot tries the other one.

## Understanding follow-up questions

"When was he born" can't be searched for. If there's an answer above it, the page sends that along, and the language model first [writes the question out in full](../src/assistant/followup.py): "when was Michelangelo born". The rest then works as for any other question, and the page shows how it was understood, with a button to ask it as a new question instead. The server itself remembers nothing.

- **The examples are turns of a conversation.** As text in the instructions, the same kind of examples got 4 to 10 of my 12 "tune" follow-ups right. As turns, and only in the language of the question, 11 of 12. On 12 others it was 9, and all 10 questions on a new subject were left alone.
- **Clear questions skip this step.** The model has to read a few hundred words for it, which takes several seconds on the server. A question with a name in it, and nothing like "it" or "there", goes straight to the search.

## Finding the pages in iFixit

1. A small language model in [Ollama](https://ollama.com) [rewrites the question](../src/assistant/rewrite.py) as a short English query. "Mon Xperia XZ1 Compact ne vibre plus" becomes "Xperia XZ1 Compact vibration issue". If Ollama isn't running, the question is used as it is.
2. A keyword search and a vector search run on that query, and a second vector search on the original question.
3. [Reciprocal rank fusion](../src/assistant/fusion.py) merges the three rankings.

The keyword search runs on the passages rather than through Kiwix's own search. Kiwix finds whole pages and wants every word to match, which few everyday questions do.

## Finding the articles in Wikipedia

The Wikipedia file from Kiwix is over 120 GB, and turning it into vectors would take weeks. It does come with its own keyword index, which [encyclopedia.py](../src/assistant/encyclopedia.py) uses to propose articles:

1. The language model rewrites the question as a short English query, with other examples than for repairs.
2. Dot looks for article titles inside the query. Wikipedia's redirects help here: "axolotls" and "Chernobyl accident" both lead to the right article. So do the names of sections.
3. The built-in search adds up to six articles that contain every word. If there are too few, the last words are dropped.
4. Those articles are split into passages. The 24 that share the most words with the query are compared with the question by the embedding model.
5. The articles are sorted by their closest passage, with a bonus for an article that the question names and for a long one. Otherwise "when was Michelangelo born" was answered with the birthday of Michelangelo Rampulla, a hockey player.

An English question goes through steps 2 and 3 a second time in its own words, because the query can lose the point: "blue sky reason" finds less than "why is the sky blue".

### Optional: an index of the introductions

The built-in search needs shared words. [intros.py](../src/assistant/intros.py) turns the first 300 characters of every article into a vector, so that Dot can also propose six articles that say the same thing in other words:

```
python -m assistant.intros wikipedia_en_all_mini_2026-09.zim --data /mnt/data/rag
```

The "mini" file from Kiwix has only the introductions, so it's quick to read, and it can be deleted afterwards. For about 7 million articles this takes the server three to four days. It can be stopped at any time, and the same command carries on. Dot uses the index once it's complete and Dot has been restarted. In a test with 7 million vectors it took 8 GB of disk, 140 MB of memory in Dot, and about 0.06 seconds per search.

## Measuring the search

```
python -m assistant.evaluate questions/ifixit.jsonl --data /mnt/data/rag
```

[The questions](../questions/ifixit.jsonl) are in English, French and Arabic, each with the page that answers it. The command shows how often that page is in the top 5 for each search and for the merged result, and lists the questions that miss.

It uses the "tune" half by default. The "test" half (`--split test`) is only for checking the final choice. On the 36 "tune" questions, rewriting and showing each page once raised the score from 25 to 32 in the top 5:

| | English | French | Arabic |
|---|---|---|---|
| Keywords and vectors for the question as asked | 16 of 20 | 5 of 9 | 4 of 7 |
| With the rewriting | 17 of 20 | 8 of 9 | 7 of 7 |

These settings were chosen on the same questions. On the 36 "test" questions, the score was 31.

Ten questions have no answer in the library, to test later that the assistant says so.

For Wikipedia, add the file. Here the right article has to be in the first three, because the model reads no more than that:

```
python -m assistant.evaluate questions/wikipedia.jsonl --data /mnt/data/rag --wikipedia FILE
```

| A million articles (`top1m_nopic`) | Tune | Test |
|---|---|---|
| Closest passage first: right article first / in the first three | 33 / 38 of 40 | 28 / 36 of 40 |
| With the bonus for the main article | 38 / 39 of 40 | 35 / 38 of 40 |

An earlier test with 60 of these questions gave the same score with 50,000 articles as with a million. In that test, before the bonus, adding the introductions of the 50,000 most important articles as vectors took the total from 54 to 56 of 60. That is the best case, because the full index has many more articles to choose from.

## Learning from real questions

I made those test questions up, and real ones are messier. So every answer has 👍 and 👎 buttons. A rating is added to `ratings.jsonl` in the data folder (or the file given with `--ratings`), together with the question, the search query, the answer and its sources. Answers nobody rates aren't saved.

```
python -m assistant.ratings ~/dot-data/ratings.jsonl > my-questions.jsonl
python -m assistant.evaluate my-questions.jsonl --data ~/dot-data
```

The first command turns each 👍 into a test question, with the cited pages as the right ones. About half go to "tune" and half to "test", decided by the text of the question, so none of them ever switches sides. A 👎 doesn't say which page would have been right, so those are listed with their answer and sources, to be looked up by hand.

The 👍 questions are ones Dot already gets right, so they mostly guard against getting worse. The 👎 ones show where it can improve.

## Writing the answer

The model gets passages from up to three pages and writes a few sentences, citing the pages by number. Wikipedia answers have their own instructions: start with the answer itself, and don't add anything from memory.

- **It doesn't retell repair steps.** It names the guide, the tools, the difficulty and the time, and links to the guide with its pictures. In tests, the 2B model mistranslated steps into French and Arabic, for example "rubber feet" as "gloves".
- **It can say that it doesn't know.** If no passage is close to the question, the model isn't asked at all. Otherwise it's told to say when the pages don't answer.
- **It reads one page when that's enough.** The 2B model often said that a guide was missing when it was the first source, because the other two were about other devices. Now [the names are compared in code](../src/assistant/device.py). If the first page is about the device in the question, the model reads only that page, and otherwise it still gets all three. On 54 questions that I kept out of the tuning, all with the right guide first, wrong "no guide" answers went from 10 to 3. What's left is mostly symptoms: asked about a crackling speaker, it can say that the guide only covers replacing it.
- **It can still be wrong.** Check the linked page before a repair.

## The web page

The source links appear as soon as the search is done, and the answer is streamed below them. The CPU can only write one answer at a time, so other questions wait for their turn. Stopping a question or closing the page frees that turn.

An answer takes up to a minute, so the page always shows what is really happening: the question appears at once, placeholders hold the place of the answer and its sources, and four steps (rephrase, search, read, write) fill up as the server reports them. The bar inside a step only moves with time. While the model reads, a passage that Dot found is already there to read. Earlier answers fold away when the next question is asked. Pasted questions are cleaned up: spacing, invisible characters, Arabic digits and length.

- **The model gets ready before the question.** It loads when the page opens, and reads the fixed instructions of its first step. After an answer it does the same for a follow-up question. Ollama remembers what the model has read, so later only the question itself is new. On my test machine this took rewriting a question from 1.7 to 0.6 seconds. Ollama unloads the model again after a few minutes without questions.
- **The last 50 answers stay in the browser**, below the start page after a reload. The server doesn't keep them. Asking the same thing again shows the earlier answer at once, with a button to really ask again. An answer with a 👎 isn't reused.
- **Every source can show its passages**, the text that Dot found on that page, to check an answer without leaving.

### What didn't make it faster

Most of the wait is the model reading: the server's CPU manages about 45 tokens a second. So I tried two shortcuts on the [80 Wikipedia questions](../questions/wikipedia.jsonl), and counted the answers that contained the right fact:

| | Right answers |
| --- | --- |
| As it is now: up to five passages | 74 |
| Three passages | 70 |
| Two passages, and no rewriting of English questions | 70 |
| No rewriting of English questions | 71 |

With less to read, it dated the battle of Verdun to 1792. A quick wrong answer isn't worth much, so both stayed out.

To see what is worth trying next, Dot logs how long each step took, without the question. `docker logs` shows lines like this one, from my test machine:

```
Answered from Wikipedia in 7.4 s (wait 0.0, rephrase 0.6, search 1.4, read 3.1, write 2.4)
```

### Memory

Ollama keeps up to 8 GB of what the model has read, whatever its container is allowed to use. With a limit of 3 GB it was killed after a few questions in a row. Setting `LLAMA_ARG_CACHE_RAM=256` (in MB) on the Ollama container prevents that, and is enough for Dot.

The server needs about 700 MB of memory with both libraries, on top of the language model in Ollama. These settings keep it from growing after each question:

```
MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=1000000 MALLOC_MMAP_THRESHOLD_=1000000
```

## Why this embedding model

I compared three models on 34 real iFixit pages and 29 questions in English, French and Arabic, using two CPU cores:

| Model | Right page first | Arabic only | Passages per second |
|---|---|---|---|
| **multilingual-e5-small, 8-bit** | 28 of 29 | 6 of 6 | 39 |
| multilingual-e5-small | 28 of 29 | 6 of 6 | 12 |
| granite-embedding-97m-multilingual-r2 | 26 of 29 | 6 of 6 | 13 |
| granite-embedding-97m-multilingual-r2, 8-bit | 22 of 29 | 4 of 6 | 14 |
| bge-small-en-v1.5 | 24 of 29 | 2 of 6 | 19 |

The test is small, so it only settles the first version. The speeds are from a newer CPU than the server's.
