#!/usr/bin/env python3

import argparse
import json
import multiprocessing
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

VERBOSE = False
EXIFTOOL = ["exiftool"]
config = Path(__file__).with_name(".ExifTool_config")
if config.is_file():
    EXIFTOOL.extend(["-config", str(config)])


def read_markdown_file(filepath):
    """
    Reads the content of a markdown file.

    Args:
        filepath (str): Path to the markdown file.

    Returns:
        str: Content of the markdown file as a string.
    """
    try:
        with open(filepath, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        print(f"Error reading markdown file {filepath}: {e}")
        sys.exit(1)


def safe_regex_extract(pattern, text, default="None"):
    """
    Safely extract text using regex with a default fallback.

    Args:
        pattern (str): Regex pattern to match.
        text (str): Text to search in.
        default (str): Default value if no match found.

    Returns:
        str: Extracted text or default value.
    """
    try:
        match = re.search(pattern, text)
        return match.group(1).strip() if match else default
    except (AttributeError, IndexError):
        return default


def parse_date_with_fallback(date_str, field_name="date"):
    """
    Parse a date string with multiple format attempts and error handling.

    Args:
        date_str (str): Date string to parse.
        field_name (str): Name of the field for error reporting.

    Returns:
        str: Formatted date string or "Unknown" if parsing fails.
    """
    if not date_str or date_str.strip() in ["", "None", "Unknown"]:
        return "Unknown"

    date_formats = ["%m/%d/%y", "%m/%d/%Y", "%Y-%m-%d", "%d/%m/%y", "%d/%m/%Y"]

    for fmt in date_formats:
        try:
            parsed_date = datetime.strptime(date_str.strip(), fmt)
            return parsed_date.strftime("%m/%d/%y")
        except ValueError:
            continue

    print(f"Warning: Could not parse {field_name} '{date_str}', using 'Unknown'")
    return "Unknown"


def parse_markdown(markdown_content):
    """
    Parses the content of a markdown file containing film roll information.

    Args:
        markdown_content (str): Content of the markdown file.

    Returns:
        list[dict]: A list of dictionaries, each containing film roll information.
    """
    film_rolls = []
    current_roll = {}
    lines = markdown_content.splitlines()
    count_rolls = sum(1 for line in lines if line.startswith("- Filmstock"))
    if VERBOSE:
        print(f"DEBUG: Found {count_rolls} rolls in input Film Manifest Markdown file")

    for line_num, line in enumerate(lines, 1):
        try:
            if line.strip().startswith("- Filmstock:"):
                if current_roll:
                    # Validate and set defaults for required fields before adding
                    current_roll = validate_and_set_defaults(current_roll)
                    film_rolls.append(current_roll)
                    if VERBOSE:
                        print(
                            f"DEBUG: Adding roll {current_roll.get('RollNum', 'Unknown')} to list of film_rolls"
                        )
                    current_roll = {}
                current_roll["FilmStock"] = safe_regex_extract(r": (.+)", line)

            elif "ISO:" in line:
                iso_value = safe_regex_extract(r"ISO: (\d+)", line, "100")
                try:
                    # Validate ISO is a number
                    int(iso_value)
                    current_roll["ISO"] = iso_value
                except ValueError:
                    print(
                        f"Warning: Invalid ISO value '{iso_value}' on line {line_num}, using '100'"
                    )
                    current_roll["ISO"] = "100"

            elif "Loaded Date:" in line:
                date_str = safe_regex_extract(r"Loaded Date: ([\d/\-]+)", line)
                current_roll["LoadDate"] = parse_date_with_fallback(date_str, "LoadDate")

            elif "Ready for Development Date:" in line:
                date_str = safe_regex_extract(r"Date: ([\d/\-]+)", line)
                current_roll["ReadyDate"] = parse_date_with_fallback(date_str, "ReadyDate")

            elif "Camera:" in line:
                current_roll["Camera"] = safe_regex_extract(r"Camera: (.+)", line)

            elif "Lens:" in line:
                current_roll["Lens"] = safe_regex_extract(r"Lens: (.+)", line)
                # Extract only the focal length (digits before "mm") from the Lens string
                lens_str = current_roll.get("Lens", "")
                focal_length_match = re.search(r"(\d+)\s*mm", lens_str)
                current_roll["FocalLength"] = (
                    focal_length_match.group(1) if focal_length_match else "Unknown"
                )

            elif "Filter:" in line:
                current_roll["Filter"] = safe_regex_extract(r"Filter: (.+)", line)

            elif "Notes:" in line:
                current_roll["Notes"] = safe_regex_extract(r"Notes: (.+)", line)

            elif "Subject:" in line:
                current_roll["Subject"] = safe_regex_extract(r"Subject: (.+)", line)

            elif "Shot Location:" in line:
                current_roll["ShotLocation"] = safe_regex_extract(r"Shot Location: (.+)", line)

            elif "Developed Date:" in line:
                date_str = safe_regex_extract(r"Developed Date: ([\d/\-]+)", line)
                current_roll["FilmProcessedDate"] = parse_date_with_fallback(
                    date_str, "FilmProcessedDate"
                )

            elif "Developed Location:" in line:
                current_roll["DevelopedBy"] = safe_regex_extract(r"Developed Location: (.+)", line)

            elif "RollNum:" in line:
                roll_num = safe_regex_extract(r"RollNum: (\d+)", line, "0000")
                try:
                    # Validate and format roll number
                    int(roll_num)
                    current_roll["RollNum"] = roll_num.zfill(4)
                except ValueError:
                    print(f"Warning: Invalid RollNum '{roll_num}' on line {line_num}, using '0000'")
                    current_roll["RollNum"] = "0000"

        except Exception as e:
            print(f"Error parsing line {line_num}: '{line}' - {e}")
            continue

    # Handle the last roll
    if current_roll:
        current_roll = validate_and_set_defaults(current_roll)
        film_rolls.append(current_roll)
        if VERBOSE:
            print(
                f"DEBUG: Adding final roll {current_roll.get('RollNum', 'Unknown')} to list of film_rolls"
            )

    # Verify we parsed all the rolls
    if len(film_rolls) != count_rolls:
        print(
            f"Warning: Mismatch on number of parsed film_rolls {len(film_rolls)} vs number in Markdown input file {count_rolls}!"
        )
        markdown_rollnums = []
        for line in lines:
            if "RollNum" in line:
                roll_num = safe_regex_extract(r"RollNum: (\d+)", line, "Unknown")
                markdown_rollnums.append(roll_num.zfill(4) if roll_num.isdigit() else roll_num)

        film_rolls_rollnums = [roll.get("RollNum", "Unknown") for roll in film_rolls]
        missing_rolls = [x for x in markdown_rollnums if x not in film_rolls_rollnums]
        if missing_rolls:
            print("Rolls in Markdown input file but not parsed:")
            print(missing_rolls)

    return film_rolls


def validate_and_set_defaults(roll):
    """
    Validate and set default values for a film roll dictionary.

    Args:
        roll (dict): Film roll dictionary to validate.

    Returns:
        dict: Validated roll with defaults set.
    """
    defaults = {
        "FilmStock": "Unknown Film",
        "ISO": "100",
        "LoadDate": "Unknown",
        "ReadyDate": "Unknown",
        "FocalLength": "Unknown",
        "Camera": "Unknown Camera",
        "Lens": "Unknown Lens",
        "Filter": "None",
        "Notes": "None",
        "Subject": "None",
        "ShotLocation": "Unknown Location",
        "FilmProcessedDate": "Unknown",
        "DevelopedBy": "Unknown Lab",
        "RollNum": "0000",
    }

    for key, default_value in defaults.items():
        if key not in roll or not roll[key] or roll[key].strip() == "":
            roll[key] = default_value
            if VERBOSE:
                print(f"DEBUG: Set default value '{default_value}' for missing field '{key}'")

    return roll


def remove_thm_files(image_directory):
    """
    Removes .thm files from image directory

    Args:
        image_directory (str): Path to the directory with image files.

    Returns:
        None
    """
    removed_count = 0
    for root, dirs, files in os.walk(image_directory):
        for filename in files:
            if filename.lower().endswith(".thm"):
                file_path = os.path.join(root, filename)
                try:
                    os.remove(file_path)
                    removed_count += 1
                    if VERBOSE:
                        print(f"Removed: {file_path}")
                except OSError as e:
                    print(f"Error removing {file_path}: {e}")

    if removed_count > 0:
        print(f"Removed {removed_count} .thm files")


def generate_photo_datetime(date_str, photo_number, hour=0, second=0):
    """Use the roll hour and the frame minute for the EXIF timestamp."""
    date = "1900:01:01"
    if date_str != "Unknown":
        try:
            date = datetime.strptime(date_str, "%m/%d/%y").strftime("%Y:%m:%d")
        except ValueError as e:
            print(f"Error generating datetime for '{date_str}': {e}")

    return f"{date} {hour:02}:{photo_number:02}:{second:02}"


def roll_schedule(rolls):
    """Assign hours in manifest order. The last entry for each roll number wins."""
    hours = Counter()
    schedule = {}
    for roll in rolls:
        date = roll.get("ReadyDate", "Unknown")
        if date == "Unknown":
            date = roll.get("LoadDate", "Unknown")
        schedule[roll["RollNum"]] = (roll, date, hours[date])
        hours[date] += 1
    return schedule


def image_metadata(roll, date, photo_number, scanner):
    """Build the expected tags for both the write and the verification pass."""
    make, _, model = roll["Camera"].partition(" ")
    tags = {
        "IFD0:Make": make,
        "IFD0:Model": model or "Camera",
        "ExifIFD:LensModel": roll["Lens"],
        "ExifIFD:ISO": roll["ISO"],
        "ExifIFD:DateTimeOriginal": date,
        "XMP-iptcCore:Location": roll["ShotLocation"],
        "XMP-iptcExt:LocationCreatedSublocation": roll["ShotLocation"],
        "IPTC:City": roll["ShotLocation"],
        "XMP-dc:Subject": roll["Subject"],
        "XMP-dc:Description": f"{roll['FilmStock']} @ ISO {roll['ISO']}",
        "IFD0:ImageDescription": roll["Notes"],
        "IPTC:Caption-Abstract": roll["Notes"],
        "IPTC:Keywords": [
            "Film Photography",
            roll["FilmStock"],
            f"{make} {model or 'Camera'}",
            f"Roll {roll['RollNum']}",
        ],
        "IFD0:Artist": "James Tooze",
        "IFD0:Copyright": f"© {datetime.today().year} James Tooze",
        "XMP-AnalogueData:Filter": roll["Filter"],
        "XMP-AnalogueData:FilmStock": roll["FilmStock"],
        "XMP-AnalogueData:FilmFormat": "35mm",
        "XMP-AnalogueData:FilmDeveloper": "Unknown",
        "XMP-AnalogueData:FilmProcessLab": roll["DevelopedBy"],
        "XMP-AnalogueData:FilmScanner": " ".join(scanner),
        "XMP-AnalogueData:FilmProcessedDate": roll["FilmProcessedDate"],
        "XMP-AnalogueData:RollNum": roll["RollNum"],
        "XMP-AnalogueData:PhotoNumber": str(photo_number),
        "XMP-AnalogueData:Subject": roll["Subject"],
        "XMP-AnalogueData:Notes": roll["Notes"],
        "ExifIFD:UserComment": f"Film: {roll['FilmStock']}, ISO {roll['ISO']}, {roll['Lens']}",
        "IPTC:SpecialInstructions": f"Developed at {roll['DevelopedBy']} on {roll['FilmProcessedDate']}",
    }
    if roll.get("FocalLength", "Unknown") != "Unknown":
        tags["ExifIFD:FocalLength"] = roll["FocalLength"]
    return tags


def verify_image(filepath, expected):
    """Read all requested tags and report each missing or incorrect value."""
    cmd = [*EXIFTOOL, "-j", "-G1", "-n", *(f"-{tag}" for tag in expected), filepath]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
        [actual] = json.loads(result.stdout)
        if not isinstance(actual, dict):
            raise TypeError("Expected one metadata record.")
    except (OSError, subprocess.SubprocessError, ValueError, TypeError) as error:
        print(f"Cannot verify {filepath}: {getattr(error, 'stderr', None) or error}")
        return False

    valid = True
    for tag, value in expected.items():
        stored = actual.get(tag)
        if isinstance(value, list):
            values = stored if isinstance(stored, list) else [stored]
            matches = sorted(map(str, values)) == sorted(value)
        else:
            matches = stored is not None and str(stored) == value
        if not matches:
            print(
                f"Verification failed for {filepath}, {tag}: expected {value!r}, found {stored!r}"
            )
            valid = False
    return valid


def collect_images(image_directory, schedule):
    """Group matched files by roll and frame number."""
    images = defaultdict(list)
    for root, _, files in os.walk(image_directory):
        for file in files:
            if not file.lower().endswith((".jpg", ".jpeg", ".tiff", ".tif")):
                continue
            # Scanner formats: 0000XXXX000YY, XXXX_YY, and XXXXYYYY.
            match = re.search(r"\d{4}(\d{4})(\d{4,5})|(\d{4})_(\d{1,2})|(\d{4})(\d{4})", file)
            if not match:
                print(f"Warning: Could not parse roll number from filename: {file}")
                continue

            roll_num, frame = (part for part in match.groups() if part is not None)
            if roll_num not in schedule:
                print(f"Warning: No matching roll found for file {file} (roll {roll_num})")
                continue
            images[roll_num].append((int(frame), os.path.join(root, file)))
    return images


def write_image(filepath, tags):
    """Write the expected fields. Preserve long IPTC values with -m."""
    cmd = [*EXIFTOOL, "-m", "-overwrite_original", "-IPTC:CodedCharacterSet=UTF8"]
    for tag, value in tags.items():
        for item in value if isinstance(value, list) else [value]:
            cmd.append(f"-{tag}={item}")
    return run_exiftool_cmd([*cmd, filepath], filepath)


def apply_exif_data(rolls, image_directory):
    """
    Applies EXIF data to image files in a directory based on film roll information.

    Args:
        rolls (list[dict]): List of dictionaries containing film roll information.
        image_directory (str): Path to the directory with image files.

    Returns:
        bool: True if all tasks and metadata checks succeed.
    """
    schedule = roll_schedule(rolls)
    images = collect_images(image_directory, schedule)
    expected = {}
    tasks = []
    failed_tasks = 0
    with ThreadPoolExecutor(max_workers=multiprocessing.cpu_count()) as executor:
        for roll_num, files in images.items():
            roll, day, hour = schedule[roll_num]
            frames = sorted({number for number, _ in files})
            if hour >= 24 or len(frames) > 3600:
                print(f"Cannot assign unique timestamps to roll {roll_num} on {day}.")
                failed_tasks += 1
                continue

            # Use consecutive seconds for rolls with frame numbers above 59.
            offsets = {
                number: index if frames[-1] >= 60 else number * 60
                for index, number in enumerate(frames)
            }
            directories = set()
            for number, path in files:
                minute, second = divmod(offsets[number], 60)
                date = generate_photo_datetime(day, minute, hour, second)
                scanner = get_original_make_model(path)
                tags = image_metadata(roll, date, number, scanner)
                expected[path] = tags
                tasks.append(executor.submit(write_image, path, tags))
                directories.add(os.path.dirname(path))

            for directory in directories:
                tasks.append(
                    executor.submit(write_exif_file, roll, os.path.join(directory, "exif.txt"))
                )

        # Wait for all tasks to complete and handle exceptions
        for future in as_completed(tasks):
            try:
                if future.result() is False:
                    failed_tasks += 1
            except Exception as e:
                print(f"Exception when processing task: {e}")
                failed_tasks += 1

    processed_files = len(expected)
    print(f"Processed {processed_files} image files")
    if failed_tasks > 0:
        print(f"Warning: {failed_tasks} tasks failed during processing")

    with ThreadPoolExecutor(max_workers=multiprocessing.cpu_count()) as executor:
        checks = [executor.submit(verify_image, path, tags) for path, tags in expected.items()]
        verified = sum(check.result() for check in as_completed(checks))
    print(f"Verified {verified} of {processed_files} image files")
    return failed_tasks == 0 and verified == processed_files


def run_exiftool_cmd(cmd, filename="unknown"):
    """
    Runs a given exiftool command using the subprocess module.

    Args:
        cmd (list): The exiftool command to run.
        filename (str): Filename for error reporting.

    Returns:
        bool: True if ExifTool exits successfully.
    """
    try:
        result = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Warning: exiftool returned non-zero exit code for {filename}: {result.stderr}")
            return False
        return True
    except Exception as e:
        print(f"Error running exiftool for {filename}: {e}")
        return False


def get_original_make_model(filepath):
    """
    Retrieves the original scanner make and model of an image file using exiftool.
    If the 'FilmScanner' EXIF field is already set, it returns that value instead.
    Args:
        filepath (str): Path to the image file.
    Returns:
        tuple: A tuple containing the make and model of the scanner.
    """
    try:
        # First, check if the FilmScanner tag is already set
        film_scanner_cmd = [
            *EXIFTOOL,
            "-s",
            "-s",
            "-s",
            "-XMP-AnalogueData:FilmScanner",
            filepath,
        ]
        scanner_result = subprocess.run(
            film_scanner_cmd, capture_output=True, text=True, check=False, timeout=10
        )

        if scanner_result.returncode == 0 and scanner_result.stdout.strip():
            scanner_info = scanner_result.stdout.strip()
            if VERBOSE:
                print(f"FilmScanner tag already set to '{scanner_info}' for {filepath}")
            # Split the scanner info into make and model
            parts = scanner_info.split(" ", 1)
            make = parts[0] if parts else "Unknown Make"
            model = parts[1] if len(parts) > 1 else "Unknown Model"
            return make, model

        # If FilmScanner tag is not set, get Make and Model
        result = subprocess.run(
            [*EXIFTOOL, "-s", "-s", "-s", "-Make", "-Model", filepath],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,  # Add timeout to prevent hanging
        )

        if result.returncode == 0:
            lines = result.stdout.strip().split("\n")
            make = lines[0].strip() if len(lines) > 0 and lines[0].strip() else "Unknown Make"
            model = lines[1].strip() if len(lines) > 1 and lines[1].strip() else "Unknown Model"

            if VERBOSE:
                print(f"Found scanner make '{make}' and model '{model}' for {filepath}")
            return (make, model)
        else:
            if VERBOSE:
                print(f"exiftool failed for {filepath}: {result.stderr}")

    except (subprocess.TimeoutExpired, FileNotFoundError, Exception) as e:
        if VERBOSE:
            print(f"Error getting scanner info for {filepath}: {e}")

    print(f"Unable to find scanner make and model on image {filepath}. Setting to 'Unknown'")
    return ("Unknown Make", "Unknown Model")


def write_exif_file(film_roll, filepath):
    """
    Writes gathered EXIF data to a text file in the roll directory

    Args:
        film_roll (dict): dictionary containing film roll information.
        filepath (str): Path to the file to write exif.txt.

    Returns:
        None
    """
    try:
        with open(filepath, "w", encoding="utf-8") as file:
            file.write(f"Camera={film_roll['Camera']}\n")
            file.write(f"Lens={film_roll['Lens']}\n")
            file.write(f"Filter={film_roll['Filter']}\n")
            file.write(f"Film={film_roll['FilmStock']}\n")
            file.write(f"ISO={film_roll['ISO']}\n")
            file.write(f"MajorityShotDate={film_roll['LoadDate']}\n")
            file.write(f"Subject={film_roll['Subject']}\n")
            file.write(f"ShotLocation={film_roll['ShotLocation']}\n")
            file.write(f"Developed={film_roll['DevelopedBy']}\n")
            file.write(f"DevelopedDate={film_roll['FilmProcessedDate']}\n")
            file.write(f"Notes={film_roll['Notes']}\n")
            file.flush()
    except OSError as e:
        print(f"Error writing exif file {filepath}: {e}")


def is_markdown_file(filepath):
    """
    Checks if the given file is a markdown file by its extension and content.

    Args:
        filepath (str): Path to the file to check.

    Returns:
        bool: True if the file is a markdown file, False otherwise.
    """
    if not filepath.lower().endswith(".md"):
        return False
    try:
        with open(filepath, encoding="utf-8") as file:
            first_line = file.readline().strip()
            return first_line.startswith("#") or first_line.startswith("-")
    except OSError:
        return False


def main():
    """
    Main function to read markdown file, parse film roll information, and apply EXIF data to image files.

    Args:
        None

    Returns:
        None
    """
    # Parse arguments
    parser = argparse.ArgumentParser(
        description="Apply EXIF data to film photography images based on a markdown manifest",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  %(prog)s --film-manifest rolls.md --images-dir /path/to/images --verbose

The markdown manifest should contain film roll information with the following supported fields:
  - Filmstock: [required] Name of the film stock
  - ISO: [optional] ISO value (default: 100)
  - Ready for Development Date: [optional] Date for frame timestamps
  - Loaded Date: [optional] Fallback date for frame timestamps (default: Unknown)
  - Camera: [optional] Camera make and model (default: Unknown Camera)
  - Lens: [optional] Lens information (default: Unknown Lens)
  - Filter: [optional] Filter used (default: None)
  - Notes: [optional] Additional notes (default: None)
  - Subject: [optional] Subject of the photos (default: None)
  - Shot Location: [optional] Location where photos were taken (default: Unknown Location)
  - Developed Date: [optional] Date film was developed (default: Unknown)
  - Developed Location: [optional] Lab that developed the film (default: Unknown Lab)
  - RollNum: [required] Roll number for matching with image files
        """,
    )
    parser.add_argument(
        "--film-manifest",
        type=str,
        help="Path to film manifest Markdown file",
        required=True,
    )
    parser.add_argument("--images-dir", type=str, help="Path to images directory", required=True)
    parser.add_argument(
        "-v",
        "--verbose",
        help="Increase logging verbosity",
        required=False,
        action="store_true",
    )
    args = parser.parse_args()

    # Ensure parsed arguments are valid
    markdown_filepath = args.film_manifest  # Path to the markdown manifest file
    if not os.path.exists(markdown_filepath):
        print(f"Film manifest file '{markdown_filepath}' does not exist. Exiting...")
        sys.exit(1)
    if not is_markdown_file(markdown_filepath):
        print(
            "Film manifest file is not a Markdown file, are you sure you entered the correct path? Exiting..."
        )
        sys.exit(1)
    images_directory = args.images_dir  # Path to the directory with image files
    if not os.path.exists(images_directory):
        print(f"Images directory '{images_directory}' does not exist. Exiting...")
        sys.exit(2)
    if not os.path.isdir(images_directory):
        print(
            "Images directory is not a directory, are you sure you entered the correct path? Exiting..."
        )
        sys.exit(2)
    global VERBOSE
    VERBOSE = args.verbose or False

    print(
        f"Running EXIFizer on images directory '{images_directory}' with film manifest '{markdown_filepath}'"
    )

    try:
        # Run the program with validated arguments
        markdown_content = read_markdown_file(markdown_filepath)
        film_rolls = parse_markdown(markdown_content)

        if not film_rolls:
            print("No film rolls found in the manifest file. Exiting...")
            sys.exit(3)

        print(f"Successfully parsed {len(film_rolls)} film rolls from manifest")
        remove_thm_files(images_directory)
        if not apply_exif_data(film_rolls, images_directory):
            sys.exit(1)
        print("EXIFizer processing completed successfully!")

    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        sys.exit(130)
    except Exception as e:
        print(f"Unexpected error during processing: {e}")
        if VERBOSE:
            import traceback

            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
