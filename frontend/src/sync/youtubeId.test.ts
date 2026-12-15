import { describe, expect, it } from "vitest";
import { youtubeId } from "./youtubeId";

const id = "M7lc1UVf-VE";
describe("youtubeId", () => {
  it.each([
    `https://www.youtube.com/watch?v=${id}`,
    `https://m.youtube.com/watch?list=abc&v=${id}&t=19`,
    `youtube.com/watch?v=${id}#t=18`,
    `  https://youtu.be/${id}?si=xyz  `,
    `https://youtube.com/shorts/${id}/`,
    `http://www.youtube.com/embed/${id}?start=9`,
  ])("accepts %s", (url) => {
    expect(youtubeId(url)).toBe(id);
  });
  it.each([
    "",
    id,
    "not a URL",
    "https://youtube.com/watch?v=tooshort",
    `https://youtube.com/watch?v=${id}x`,
    `https://youtube.com/watch?v=${id}&v=${id}`,
    `https://www.youtube.com.example.org/watch?v=${id}`,
    `https://notyoutube.com/shorts/${id}`,
    `https://youtube.com@example.org/watch?v=${id}`,
    `https://example.org@youtu.be/${id}`,
    `https://youtube.com:8080/watch?v=${id}`,
    `https://youtu.be/${id}/unexpected`,
    `https://youtube.com/results?v=${id}`,
    `ftp://youtube.com/watch?v=${id}`,
    "https://youtu.be/1234567890!",
  ])("rejects %s", (url) => {
    expect(youtubeId(url)).toBeNull();
  });
});
