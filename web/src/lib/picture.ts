// A picture for a text box (phase 128): made smaller here, then an AI reads its text. Drawing it
// again also drops what a phone writes into a photo, such as where it was taken.

const LONGEST = 2000; // pixels: enough for a page of small print
const TYPES = /\.(png|jpe?g|gif|webp|heic|heif|bmp|tiff?)$/i;

export const PICTURE_TYPES = ".png,.jpg,.jpeg,.gif,.webp,.heic";

export function isPicture(file: { name: string; type: string }): boolean {
  return TYPES.test(file.name) || (/^image\//.test(file.type) && file.type !== "image/svg+xml");
}

/** The size to draw it at: as it is, or the longest side cut to LONGEST. */
export function fit(width: number, height: number, longest = LONGEST): { width: number; height: number } {
  const by = Math.min(1, longest / Math.max(width, height, 1));
  return { width: Math.max(1, Math.round(width * by)), height: Math.max(1, Math.round(height * by)) };
}

/** The picture as a JPEG no larger than needed. Throws a sentence when this browser can't open it. */
export async function smaller(file: File): Promise<Blob> {
  let picture: ImageBitmap;
  try {
    picture = await createImageBitmap(file);
  } catch {
    throw new Error(
      /\.hei[cf]$/i.test(file.name)
        ? "this browser can't open HEIC photos. Save it as JPEG and add that one."
        : "this picture can't be opened. Save it as PNG or JPEG and add that one.",
    );
  }
  const size = fit(picture.width, picture.height);
  const canvas = document.createElement("canvas");
  canvas.width = size.width;
  canvas.height = size.height;
  const draw = canvas.getContext("2d");
  if (!draw) throw new Error("this browser can't prepare the picture.");
  draw.fillStyle = "white"; // see-through parts would turn black
  draw.fillRect(0, 0, size.width, size.height);
  draw.drawImage(picture, 0, 0, size.width, size.height);
  picture.close();
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.88));
  if (!blob) throw new Error("this browser can't prepare the picture.");
  return blob;
}
