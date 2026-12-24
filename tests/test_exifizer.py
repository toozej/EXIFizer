from unittest.mock import patch

import pytest

import exifizer


class TestReadMarkdownFile:
    def test_read_valid_file(self, tmp_path):
        content = "# Test Markdown\n- Filmstock: Kodak Portra 400"
        filepath = tmp_path / "test.md"
        filepath.write_text(content)
        result = exifizer.read_markdown_file(str(filepath))
        assert result == content

    def test_read_nonexistent_file(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            exifizer.read_markdown_file("/nonexistent/path/file.md")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Error reading markdown file" in captured.out

    def test_read_file_with_encoding(self, tmp_path):
        content = "# Test\n- Filmstock: Fujifilm"
        filepath = tmp_path / "test.md"
        filepath.write_text(content, encoding="utf-8")
        result = exifizer.read_markdown_file(str(filepath))
        assert result == content


class TestSafeRegexExtract:
    def test_extract_match(self):
        text = "Filmstock: Kodak Portra 400"
        result = exifizer.safe_regex_extract(r": (.+)", text)
        assert result == "Kodak Portra 400"

    def test_extract_no_match_returns_default(self):
        text = "No colon here"
        result = exifizer.safe_regex_extract(r": (.+)", text)
        assert result == "None"

    def test_extract_custom_default(self):
        text = "No match"
        result = exifizer.safe_regex_extract(r"ISO: (\d+)", text, "100")
        assert result == "100"

    def test_extract_numeric_value(self):
        text = "ISO: 400"
        result = exifizer.safe_regex_extract(r"ISO: (\d+)", text)
        assert result == "400"


class TestParseDateWithFallback:
    def test_parse_mm_dd_yy_format(self):
        result = exifizer.parse_date_with_fallback("01/15/24", "test")
        assert result == "01/15/24"

    def test_parse_mm_dd_yyyy_format(self):
        result = exifizer.parse_date_with_fallback("01/15/2024", "test")
        assert result == "01/15/24"

    def test_parse_yyyy_mm_dd_format(self):
        result = exifizer.parse_date_with_fallback("2024-01-15", "test")
        assert result == "01/15/24"

    def test_parse_dd_mm_yy_format(self):
        result = exifizer.parse_date_with_fallback("15/01/24", "test")
        assert result == "01/15/24"

    def test_parse_invalid_date_returns_unknown(self, capsys):
        result = exifizer.parse_date_with_fallback("invalid-date", "test")
        assert result == "Unknown"
        captured = capsys.readouterr()
        assert "Warning" in captured.out

    def test_parse_empty_string_returns_unknown(self):
        result = exifizer.parse_date_with_fallback("", "test")
        assert result == "Unknown"

    def test_parse_none_string_returns_unknown(self):
        result = exifizer.parse_date_with_fallback("None", "test")
        assert result == "Unknown"

    def test_parse_unknown_string_returns_unknown(self):
        result = exifizer.parse_date_with_fallback("Unknown", "test")
        assert result == "Unknown"


class TestValidateAndSetDefaults:
    def test_valid_roll_no_changes(self):
        roll = {
            "FilmStock": "Kodak Portra 400",
            "ISO": "400",
            "LoadDate": "01/15/24",
            "Camera": "Canon AE-1",
            "Lens": "50mm f/1.4",
            "Filter": "None",
            "Notes": "Test notes",
            "Subject": "Portrait",
            "ShotLocation": "New York",
            "FilmProcessedDate": "01/20/24",
            "DevelopedBy": "Local Lab",
            "RollNum": "0001",
        }
        result = exifizer.validate_and_set_defaults(roll)
        assert result == roll

    def test_empty_roll_gets_defaults(self):
        roll = {}
        result = exifizer.validate_and_set_defaults(roll)
        assert result["FilmStock"] == "Unknown Film"
        assert result["ISO"] == "100"
        assert result["LoadDate"] == "Unknown"
        assert result["Camera"] == "Unknown Camera"
        assert result["Lens"] == "Unknown Lens"
        assert result["Filter"] == "None"
        assert result["Notes"] == "None"
        assert result["Subject"] == "None"
        assert result["ShotLocation"] == "Unknown Location"
        assert result["FilmProcessedDate"] == "Unknown"
        assert result["DevelopedBy"] == "Unknown Lab"
        assert result["RollNum"] == "0000"

    def test_partial_roll_gets_missing_defaults(self):
        roll = {"FilmStock": "Kodak Portra 400", "ISO": "400"}
        result = exifizer.validate_and_set_defaults(roll)
        assert result["FilmStock"] == "Kodak Portra 400"
        assert result["ISO"] == "400"
        assert result["LoadDate"] == "Unknown"
        assert result["Camera"] == "Unknown Camera"

    def test_empty_values_get_defaults(self):
        roll = {"FilmStock": "", "ISO": "   "}
        result = exifizer.validate_and_set_defaults(roll)
        assert result["FilmStock"] == "Unknown Film"
        assert result["ISO"] == "100"


class TestParseMarkdown:
    def test_parse_single_roll(self):
        content = """# Film Roll
- Filmstock: Kodak Portra 400
- ISO: 400
- Loaded Date: 01/15/24
- Camera: Canon AE-1
- Lens: 50mm f/1.4
- Filter: None
- Notes: Test roll
- Subject: Portrait
- Shot Location: New York
- Developed Date: 01/20/24
- Developed Location: Local Lab
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert len(result) == 1
        assert result[0]["FilmStock"] == "Kodak Portra 400"
        assert result[0]["ISO"] == "400"
        assert result[0]["LoadDate"] == "01/15/24"
        assert result[0]["Camera"] == "Canon AE-1"
        assert result[0]["Lens"] == "50mm f/1.4"
        assert result[0]["FocalLength"] == "50"
        assert result[0]["RollNum"] == "0001"

    def test_parse_multiple_rolls(self):
        content = """# Film Rolls
- Filmstock: Kodak Portra 400
- ISO: 400
- RollNum: 0001

- Filmstock: Fujifilm Superia
- ISO: 200
- RollNum: 0002
"""
        result = exifizer.parse_markdown(content)
        assert len(result) == 2
        assert result[0]["FilmStock"] == "Kodak Portra 400"
        assert result[1]["FilmStock"] == "Fujifilm Superia"

    def test_parse_extract_focal_length(self):
        content = """- Filmstock: Test Film
- Lens: 35mm f/2.8
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["FocalLength"] == "35"

    def test_parse_zoom_lens_extracts_focal_length_with_mm_suffix(self):
        content = """- Filmstock: Test Film
- Lens: 35-70mm f/3.5
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["FocalLength"] == "70"

    def test_parse_whitespace_values_trimmed(self):
        content = """- Filmstock:   Kodak Portra 400
- Camera:   Canon AE-1
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["FilmStock"] == "Kodak Portra 400"
        assert result[0]["Camera"] == "Canon AE-1"

    def test_parse_empty_optional_field_uses_default(self):
        content = """- Filmstock: Test Film
- ISO:
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["ISO"] == "100"

    def test_parse_missing_filmstock_uses_default(self):
        content = """- RollNum: 0001
- Camera: Canon AE-1
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["FilmStock"] == "Unknown Film"
        assert result[0]["RollNum"] == "0001"

    def test_parse_fields_out_of_order(self):
        content = """- Filmstock: Fujifilm Superia
- RollNum: 0002
- ISO: 200
"""
        result = exifizer.parse_markdown(content)
        assert len(result) == 1
        assert result[0]["RollNum"] == "0002"
        assert result[0]["FilmStock"] == "Fujifilm Superia"
        assert result[0]["ISO"] == "200"

    def test_parse_unknown_field_ignored(self):
        content = """- Filmstock: Test Film
- UnknownField: some value
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert "UnknownField" not in result[0]
        assert result[0]["FilmStock"] == "Test Film"

    def test_parse_focal_length_no_match(self):
        content = """- Filmstock: Test Film
- Lens: Unknown Lens
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["FocalLength"] == "Unknown"

    def test_parse_invalid_iso_uses_default(self):
        content = """- Filmstock: Test Film
- ISO: invalid
- RollNum: 0001
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["ISO"] == "100"

    def test_parse_invalid_rollnum_uses_default(self):
        content = """- Filmstock: Test Film
- RollNum: invalid
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["RollNum"] == "0000"

    def test_parse_rollnum_padding(self):
        content = """- Filmstock: Test Film
- RollNum: 5
"""
        result = exifizer.parse_markdown(content)
        assert result[0]["RollNum"] == "0005"


class TestGeneratePhotoDatetime:
    def test_generate_datetime_valid_date(self):
        result = exifizer.generate_photo_datetime("01/15/24", 5)
        assert result == "2024:01:15 00:05:00"

    def test_generate_datetime_unknown_date(self):
        result = exifizer.generate_photo_datetime("Unknown", 10)
        assert result == "1900:01:01 00:10:00"

    def test_generate_datetime_photo_number_padding(self):
        result = exifizer.generate_photo_datetime("01/15/24", 3)
        assert "00:03:00" in result

    def test_generate_datetime_invalid_format(self, capsys):
        result = exifizer.generate_photo_datetime("invalid", 1)
        assert result == "1900:01:01 00:01:00"
        captured = capsys.readouterr()
        assert "Error generating datetime" in captured.out


class TestRemoveThmFiles:
    def test_remove_thm_files(self, tmp_path):
        thm_file = tmp_path / "test.thm"
        jpg_file = tmp_path / "test.jpg"
        thm_file.write_text("thumbnail")
        jpg_file.write_text("image")
        exifizer.remove_thm_files(str(tmp_path))
        assert not thm_file.exists()
        assert jpg_file.exists()

    def test_remove_thm_files_case_insensitive(self, tmp_path):
        thm_upper = tmp_path / "test.THM"
        thm_lower = tmp_path / "test2.thm"
        thm_upper.write_text("thumbnail")
        thm_lower.write_text("thumbnail")
        exifizer.remove_thm_files(str(tmp_path))
        assert not thm_upper.exists()
        assert not thm_lower.exists()

    def test_no_thm_files_to_remove(self, tmp_path, capsys):
        jpg_file = tmp_path / "test.jpg"
        jpg_file.write_text("image")
        exifizer.remove_thm_files(str(tmp_path))
        captured = capsys.readouterr()
        assert "Removed" not in captured.out


class TestWriteExifFile:
    def test_write_exif_file(self, tmp_path):
        roll = {
            "Camera": "Canon AE-1",
            "Lens": "50mm f/1.4",
            "Filter": "UV Filter",
            "FilmStock": "Kodak Portra 400",
            "ISO": "400",
            "LoadDate": "01/15/24",
            "Subject": "Portrait",
            "ShotLocation": "New York",
            "DevelopedBy": "Local Lab",
            "FilmProcessedDate": "01/20/24",
            "Notes": "Test notes",
        }
        filepath = tmp_path / "exif.txt"
        exifizer.write_exif_file(roll, str(filepath))
        content = filepath.read_text()
        assert "Camera=Canon AE-1" in content
        assert "Lens=50mm f/1.4" in content
        assert "Film=Kodak Portra 400" in content
        assert "ISO=400" in content

    def test_write_exif_file_error(self, capsys):
        exifizer.write_exif_file({}, "/nonexistent/path/exif.txt")
        captured = capsys.readouterr()
        assert "Error writing exif file" in captured.out


class TestIsMarkdownFile:
    def test_valid_md_extension_with_hash(self, tmp_path):
        filepath = tmp_path / "test.md"
        filepath.write_text("# Title\nContent")
        assert exifizer.is_markdown_file(str(filepath)) is True

    def test_valid_md_extension_with_dash(self, tmp_path):
        filepath = tmp_path / "test.md"
        filepath.write_text("- List item\nMore content")
        assert exifizer.is_markdown_file(str(filepath)) is True

    def test_invalid_extension(self, tmp_path):
        filepath = tmp_path / "test.txt"
        filepath.write_text("# Title")
        assert exifizer.is_markdown_file(str(filepath)) is False

    def test_nonexistent_file(self):
        assert exifizer.is_markdown_file("/nonexistent/path/file.md") is False

    def test_md_file_without_markdown_content(self, tmp_path):
        filepath = tmp_path / "test.md"
        filepath.write_text("Just plain text")
        assert exifizer.is_markdown_file(str(filepath)) is False

    def test_empty_md_file(self, tmp_path):
        filepath = tmp_path / "test.md"
        filepath.write_text("")
        assert exifizer.is_markdown_file(str(filepath)) is False


class TestRunExiftoolCmd:
    def test_run_exiftool_cmd_success(self):
        cmd = ["echo", "test"]
        exifizer.run_exiftool_cmd(cmd, "test.jpg")

    @patch("exifizer.subprocess.run")
    @patch("exifizer.VERBOSE", True)
    def test_run_exiftool_cmd_non_zero_exit(self, mock_run, capsys):
        import subprocess

        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="error"
        )
        cmd = ["exiftool", "test.jpg"]
        exifizer.run_exiftool_cmd(cmd, "test.jpg")
        captured = capsys.readouterr()
        assert "Warning" in captured.out

    @patch("exifizer.subprocess.run")
    def test_run_exiftool_cmd_exception(self, mock_run, capsys):
        mock_run.side_effect = Exception("test error")
        cmd = ["exiftool", "test.jpg"]
        exifizer.run_exiftool_cmd(cmd, "test.jpg")
        captured = capsys.readouterr()
        assert "Error running exiftool" in captured.out


class TestGetOriginalMakeModel:
    @patch("exifizer.subprocess.run")
    def test_get_make_model_success(self, mock_run):
        import subprocess

        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr=""
        )
        mock_run.side_effect = [
            subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr=""),
            subprocess.CompletedProcess(
                args=[], returncode=0, stdout="Canon\nCanoscan 9000F", stderr=""
            ),
        ]
        result = exifizer.get_original_make_model("test.jpg")
        assert result == ("Canon", "Canoscan 9000F")

    @patch("exifizer.subprocess.run")
    def test_get_make_model_with_existing_scanner(self, mock_run):
        import subprocess

        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="Epson V600", stderr=""
        )
        result = exifizer.get_original_make_model("test.jpg")
        assert result == ("Epson", "V600")

    @patch("exifizer.subprocess.run")
    def test_get_make_model_failure(self, mock_run, capsys):
        import subprocess

        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="error"
        )
        result = exifizer.get_original_make_model("test.jpg")
        assert result == ("Unknown Make", "Unknown Model")
        captured = capsys.readouterr()
        assert "Unable to find scanner" in captured.out

    @patch("exifizer.subprocess.run")
    def test_get_make_model_timeout(self, mock_run, capsys):
        import subprocess

        mock_run.side_effect = subprocess.TimeoutExpired(cmd="exiftool", timeout=10)
        result = exifizer.get_original_make_model("test.jpg")
        assert result == ("Unknown Make", "Unknown Model")


class TestMain:
    def test_main_missing_manifest(self, capsys):
        with (
            pytest.raises(SystemExit) as exc_info,
            patch(
                "sys.argv",
                ["exifizer", "--film-manifest", "/nonexistent.md", "--images-dir", "/tmp"],
            ),
        ):
            exifizer.main()
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "does not exist" in captured.out

    def test_main_missing_images_dir(self, capsys, tmp_path):
        manifest = tmp_path / "test.md"
        manifest.write_text("# Test\n- Filmstock: Test")
        with (
            pytest.raises(SystemExit) as exc_info,
            patch(
                "sys.argv",
                ["exifizer", "--film-manifest", str(manifest), "--images-dir", "/nonexistent/dir"],
            ),
        ):
            exifizer.main()
        assert exc_info.value.code == 2

    def test_main_non_markdown_file(self, capsys, tmp_path):
        txt_file = tmp_path / "test.txt"
        txt_file.write_text("not markdown")
        with (
            pytest.raises(SystemExit) as exc_info,
            patch(
                "sys.argv",
                ["exifizer", "--film-manifest", str(txt_file), "--images-dir", str(tmp_path)],
            ),
        ):
            exifizer.main()
        assert exc_info.value.code == 1

    def test_main_empty_manifest(self, capsys, tmp_path):
        manifest = tmp_path / "test.md"
        manifest.write_text("# Empty\nNo rolls here")
        with (
            pytest.raises(SystemExit) as exc_info,
            patch(
                "sys.argv",
                ["exifizer", "--film-manifest", str(manifest), "--images-dir", str(tmp_path)],
            ),
        ):
            exifizer.main()
        assert exc_info.value.code == 3


class TestApplyExifData:
    def test_apply_exif_data_no_images(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001", "FilmStock": "Test", "LoadDate": "01/15/24"}]
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_with_images(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "0001",
                "FilmStock": "Kodak Portra 400",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "New York",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        jpg_file = tmp_path / "0000000100010.jpg"
        jpg_file.write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_filename_convention_two(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "0001",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        jpg_file = tmp_path / "0001_5.jpg"
        jpg_file.write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_filename_convention_three(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        tif_file = tmp_path / "46400009.TIF"
        tif_file.write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_filename_convention_three_lower_extension(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        tif_file = tmp_path / "46400009.tif"
        tif_file.write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_filename_convention_three_padded_roll(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "0010",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        jpg_file = tmp_path / "00100009.jpg"
        jpg_file.write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_filename_convention_three_high_photo_number(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        tif_file = tmp_path / "46400036.TIF"
        tif_file.write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_filename_convention_three_no_matching_roll(self, tmp_path, capsys):
        rolls = [{"RollNum": "0002"}]
        tif_file = tmp_path / "46400009.TIF"
        tif_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "No matching roll found" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_noncompliant_no_digits(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "image.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_noncompliant_too_few_digits(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "123.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_noncompliant_four_digits_only(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "1234.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_noncompliant_seven_digits(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "1234567.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_noncompliant_wrong_separator(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "0001-5.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_noncompliant_embedded_short_digits(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "IMG_2024.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_multiple_files_same_roll(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        (tmp_path / "46400001.TIF").write_text("fake image 1")
        (tmp_path / "46400002.TIF").write_text("fake image 2")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 2 image files" in captured.out

    def test_apply_exif_data_subdirectory(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        subdir = tmp_path / "roll_4640"
        subdir.mkdir()
        (subdir / "46400009.TIF").write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 1 image files" in captured.out

    def test_apply_exif_data_uses_last_matching_roll(self, tmp_path):
        rolls = [
            {
                "RollNum": "0001",
                "FilmStock": "First Roll",
                "ISO": "100",
                "LoadDate": "01/01/24",
                "Camera": "First Camera",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "First",
                "Subject": "First",
                "ShotLocation": "First",
                "FilmProcessedDate": "01/02/24",
                "DevelopedBy": "First Lab",
            },
            {
                "RollNum": "0001",
                "FilmStock": "Second Roll",
                "ISO": "200",
                "LoadDate": "02/01/24",
                "Camera": "Second Camera",
                "Lens": "35mm f/2",
                "FocalLength": "35",
                "Filter": "UV",
                "Notes": "Second",
                "Subject": "Second",
                "ShotLocation": "Second",
                "FilmProcessedDate": "02/02/24",
                "DevelopedBy": "Second Lab",
            },
        ]
        (tmp_path / "0001_5.jpg").write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                with patch("exifizer.write_exif_file") as mock_write:
                    exifizer.apply_exif_data(rolls, str(tmp_path))
        used_roll = mock_write.call_args[0][0]
        assert used_roll["FilmStock"] == "Second Roll"
        assert used_roll["ISO"] == "200"

    def test_apply_exif_data_case_insensitive_extensions(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        (tmp_path / "46400001.JPEG").write_text("fake image")
        (tmp_path / "46400002.Tiff").write_text("fake image")
        (tmp_path / "46400003.TIF").write_text("fake image")
        (tmp_path / "46400004.jpg").write_text("fake image")
        with patch("exifizer.get_original_make_model", return_value=("Canon", "Scanner")):
            with patch("exifizer.run_exiftool_cmd"):
                exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 4 image files" in captured.out

    def test_apply_exif_data_ignores_non_image_files(self, tmp_path, capsys):
        rolls = [
            {
                "RollNum": "4640",
                "FilmStock": "Test",
                "ISO": "400",
                "LoadDate": "01/15/24",
                "Camera": "Canon AE-1",
                "Lens": "50mm f/1.4",
                "FocalLength": "50",
                "Filter": "None",
                "Notes": "Test",
                "Subject": "Portrait",
                "ShotLocation": "NYC",
                "FilmProcessedDate": "01/20/24",
                "DevelopedBy": "Lab",
            }
        ]
        (tmp_path / "46400009.png").write_text("fake image")
        (tmp_path / "46400009.txt").write_text("not an image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Processed 0 image files" in captured.out

    def test_apply_exif_data_unmatched_filename(self, tmp_path, capsys):
        rolls = [{"RollNum": "0001"}]
        jpg_file = tmp_path / "invalid_name.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "Could not parse roll number" in captured.out

    def test_apply_exif_data_no_matching_roll(self, tmp_path, capsys):
        rolls = [{"RollNum": "0002"}]
        jpg_file = tmp_path / "0000000100010.jpg"
        jpg_file.write_text("fake image")
        exifizer.apply_exif_data(rolls, str(tmp_path))
        captured = capsys.readouterr()
        assert "No matching roll found" in captured.out


def test_verify_after_all_writes_in_manifest_order(tmp_path, monkeypatch):
    rolls = exifizer.parse_markdown("""- Filmstock: First
    - Loaded Date: 01/01/24
    - Ready for Development Date: 02/03/24
    - RollNum: 9000
- Filmstock: Other day
    - Loaded Date: 02/04/24
    - RollNum: 1234
- Filmstock: Last
    - Ready for Development Date: 2024-02-03
    - RollNum: 0001
""")
    files = ["0001_2.tif", "9000_36.jpg", "12340001.TIF", "0000900000001.jpg"]
    for name in files:
        (tmp_path / name).touch()

    written = {}
    checked = {}

    def write(path, tags):
        written[path] = tags.copy()
        return True

    def verify(path, tags):
        assert len(written) == len(files)
        assert written[path] == tags
        checked[path] = tags["ExifIFD:DateTimeOriginal"]
        return True

    monkeypatch.setattr(exifizer, "get_original_make_model", lambda path: ("Test", "Scanner"))
    monkeypatch.setattr(exifizer, "write_image", write)
    monkeypatch.setattr(exifizer, "verify_image", verify)
    assert exifizer.apply_exif_data(rolls, str(tmp_path))
    assert checked == {
        str(tmp_path / "0000900000001.jpg"): "2024:02:03 00:01:00",
        str(tmp_path / "9000_36.jpg"): "2024:02:03 00:36:00",
        str(tmp_path / "0001_2.tif"): "2024:02:03 01:02:00",
        str(tmp_path / "12340001.TIF"): "2024:02:04 00:01:00",
    }


@patch("exifizer.subprocess.run")
def test_verification_checks_all_fields(mock_run, capsys):
    expected = {
        "ExifIFD:ISO": "400",
        "XMP-AnalogueData:RollNum": "0001",
        "IPTC:Keywords": ["Film Photography", "Roll 0001"],
    }
    mock_run.return_value.stdout = """[{"ExifIFD:ISO":400,"XMP-AnalogueData:RollNum":"0001",
        "IPTC:Keywords":["Roll 0001","Film Photography"]}]"""
    assert exifizer.verify_image("frame.jpg", expected)
    mock_run.return_value.stdout = '[{"ExifIFD:ISO":100}]'
    assert not exifizer.verify_image("frame.jpg", expected)
    output = capsys.readouterr().out
    for tag in expected:
        assert tag in output
    mock_run.return_value.stdout = "invalid JSON"
    assert not exifizer.verify_image("frame.jpg", expected)


def test_failed_read_still_checks_other_images(tmp_path, monkeypatch, capsys):
    manifest = tmp_path / "roll.md"
    manifest.write_text("- Filmstock: Test\n- RollNum: 1234\n")
    (tmp_path / "1234_1.jpg").touch()
    (tmp_path / "1234_2.jpg").touch()
    monkeypatch.setattr(
        "sys.argv", ["exifizer", "--film-manifest", str(manifest), "--images-dir", str(tmp_path)]
    )
    with (
        patch("exifizer.get_original_make_model", return_value=("Test", "Scanner")),
        patch("exifizer.run_exiftool_cmd", return_value=True),
        patch("exifizer.subprocess.run", side_effect=OSError("Read failed")) as read,
        pytest.raises(SystemExit) as result,
    ):
        exifizer.main()
    assert result.value.code == 1
    assert read.call_count == 2
    assert "Verified 0 of 2 image files" in capsys.readouterr().out


def test_large_frame_numbers_stay_in_roll_hour(tmp_path):
    rolls = exifizer.parse_markdown("- Filmstock: Test\n- RollNum: 1234\n")
    for number in (9999, 60, 9):
        (tmp_path / f"1234{number:04}.tif").touch()
    with (
        patch("exifizer.get_original_make_model", return_value=("Test", "Scanner")),
        patch("exifizer.write_image", return_value=True) as write,
        patch("exifizer.verify_image", return_value=True),
    ):
        assert exifizer.apply_exif_data(rolls, str(tmp_path))
    times = {
        tags["XMP-AnalogueData:PhotoNumber"]: tags["ExifIFD:DateTimeOriginal"]
        for (_, tags), _ in write.call_args_list
    }
    assert times == {
        "9": "1900:01:01 00:00:00",
        "60": "1900:01:01 00:00:01",
        "9999": "1900:01:01 00:00:02",
    }


def test_25th_roll_cannot_use_next_day(tmp_path, capsys):
    rolls = [{"RollNum": f"{number:04}", "ReadyDate": "02/03/24"} for number in range(25)]
    (tmp_path / "0024_1.jpg").touch()
    with patch("exifizer.write_image") as write:
        assert not exifizer.apply_exif_data(rolls, str(tmp_path))
    write.assert_not_called()
    assert "0024" in capsys.readouterr().out


def test_rerun_preserves_scanner_and_reports_failed_write(tmp_path):
    rolls = exifizer.parse_markdown("""- Filmstock: Test
    - Camera: Nikon F3
    - Ready for Development Date: 03/15/24
    - RollNum: 0007
""")
    image = tmp_path / "0007_8.jpg"
    image.touch()
    with (
        patch("exifizer.subprocess.run") as run,
        patch("exifizer.run_exiftool_cmd", return_value=False) as write,
        patch("exifizer.verify_image", return_value=True) as verify,
    ):
        run.return_value.returncode = 0
        run.return_value.stdout = "Epson V600\n"
        assert not exifizer.apply_exif_data(rolls, str(tmp_path))
    assert run.call_count == 1
    assert "-XMP-AnalogueData:FilmScanner" in run.call_args.args[0]
    command = write.call_args.args[0]
    assert "-XMP-AnalogueData:FilmScanner=Epson V600" in command
    assert "-ExifIFD:DateTimeOriginal=2024:03:15 00:08:00" in command
    assert "-XMP-AnalogueData:PhotoNumber=8" in command
    assert "-IFD0:Make=Nikon" in command
    assert "-IFD0:Model=F3" in command
    verify.assert_called_once()
    path, expected = verify.call_args.args
    assert path == str(image)
    for tag, value in expected.items():
        for item in value if isinstance(value, list) else [value]:
            assert f"-{tag}={item}" in command
