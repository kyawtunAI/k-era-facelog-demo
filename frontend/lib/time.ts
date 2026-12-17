/** Company time zone. Must match the backend's TIMEZONE (Asia/Bangkok, UTC+7). */
export const TIMEZONE = "Asia/Bangkok";
export const TIMEZONE_LABEL = "Thailand time";

const clock = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: TIMEZONE,
});

const longDate = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "long",
  timeZone: TIMEZONE,
});

/** "08:52" in company time. */
export const formatTime = (value: string | Date) =>
  clock.format(new Date(value));

/** "21 December 2026" in company time. */
export const formatDate = (value: string | Date) =>
  longDate.format(new Date(value));
