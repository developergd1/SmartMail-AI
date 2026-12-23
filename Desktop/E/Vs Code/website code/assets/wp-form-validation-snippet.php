<?php
/**
 * Growth India — Server-Side Phone & Email Validation Snippet
 *
 * How to use in WordPress:
 * Paste this file's contents into your Child Theme `functions.php`
 * OR into the "Code Snippets" / "WPCode" plugin (PHP Snippet, Run Everywhere).
 *
 * Includes:
 * 1. Indian 10-digit mobile validation (^[6-9]\d{9}$ + fake number block)
 * 2. Strict email format validation + disposable/test domain block
 * Works for BOTH Contact Form 7 AND Elementor Pro Form Widgets.
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit;
}

/**
 * Shared Indian 10-digit mobile number validator.
 *
 * @param string $raw_value Submitted phone value.
 * @return string Empty string if valid, otherwise error message.
 */
function gi_validate_indian_mobile_number( $raw_value ) {
    $val = trim( (string) $raw_value );
    if ( '' === $val ) {
        return 'Phone number is required.';
    }

    if ( ! preg_match( '/^[6-9]\d{9}$/', $val ) ) {
        return 'Please enter a valid 10-digit Indian mobile number (starting with 6, 7, 8, or 9).';
    }

    // Reject repeated single digit (e.g. 9999999999, 6666666666)
    if ( preg_match( '/^(\d)\1{9}$/', $val ) ) {
        return 'Please enter a real, active 10-digit mobile number.';
    }

    $fake_numbers = array(
        '6666666666', '7777777777', '8888888888', '9999999999',
        '6789012345', '7890123456', '8901234567', '9012345678',
        '9876543210', '9876543211', '9988776655', '6543210987',
        '9000000000', '8000000000', '7000000000', '6000000000',
    );

    if ( in_array( $val, $fake_numbers, true ) ) {
        return 'Please enter a real, active 10-digit mobile number.';
    }

    return '';
}

/**
 * Shared strict email format & disposable domain validator.
 *
 * @param string $raw_value Submitted email value.
 * @return string Empty string if valid, otherwise error message.
 */
function gi_validate_strict_email_address( $raw_value ) {
    $email = strtolower( trim( (string) $raw_value ) );
    if ( '' === $email ) {
        return 'Email address is required.';
    }

    if ( strlen( $email ) > 254 || false !== strpos( $email, '..' ) || ! filter_var( $email, FILTER_VALIDATE_EMAIL ) ) {
        return 'Please enter a valid email address (e.g. name@company.com).';
    }

    $parts  = explode( '@', $email );
    $local  = isset( $parts[0] ) ? $parts[0] : '';
    $domain = isset( $parts[1] ) ? $parts[1] : '';

    if ( '' === $local || strlen( $local ) > 64 || '.' === $local[0] || '.' === substr( $local, -1 ) ) {
        return 'Please enter a valid email address.';
    }

    $labels = explode( '.', $domain );
    $tld    = end( $labels );
    if ( count( $labels ) < 2 || ! preg_match( '/^[a-z]{2,}$/', (string) $tld ) ) {
        return 'Please enter an email with a valid domain extension (e.g. .com, .co, .in).';
    }

    $blocked_domains = array(
        'example.com', 'example.org', 'example.net', 'test.com', 'test.in',
        'abc.com', 'xyz.com', 'invalid.com', 'domain.com', 'email.com',
        'none.com', 'na.com', 'noemail.com',
        'mailinator.com', 'tempmail.com', 'temp-mail.org', 'temp-mail.io',
        'guerrillamail.com', 'guerrillamail.org', 'guerrillamail.net',
        'sharklasers.com', 'grr.la', 'yopmail.com', 'yopmail.fr', 'yopmail.net',
        '10minutemail.com', '10minutemail.net', 'trashmail.com', 'trashmail.net',
        'throwawaymail.com', 'fakeinbox.com', 'getnada.com', 'maildrop.cc',
        'dispostable.com', 'mintemail.com', 'mohmal.com', 'tempail.com',
        'emailondeck.com', 'burnermail.io', 'mailnesia.com', 'mytemp.email',
        'tempr.email', 'discard.email',
    );

    if ( in_array( $domain, $blocked_domains, true ) ) {
        return 'Temporary or test email addresses are not allowed.';
    }

    return '';
}

/**
 * Contact Form 7 — Server-Side Phone & Email Validation
 */
function gi_cf7_validate_tel_callback( $result, $tag ) {
    $name = $tag->name;
    // phpcs:ignore WordPress.Security.NonceVerification.Missing
    $value = isset( $_POST[ $name ] ) ? sanitize_text_field( wp_unslash( $_POST[ $name ] ) ) : '';

    if ( '' === trim( $value ) && ! $tag->is_required() ) {
        return $result;
    }

    $error = gi_validate_indian_mobile_number( $value );
    if ( '' !== $error ) {
        $result->invalidate( $tag, $error );
    }

    return $result;
}
add_filter( 'wpcf7_validate_tel', 'gi_cf7_validate_tel_callback', 20, 2 );
add_filter( 'wpcf7_validate_tel*', 'gi_cf7_validate_tel_callback', 20, 2 );

function gi_cf7_validate_email_callback( $result, $tag ) {
    $name = $tag->name;
    // phpcs:ignore WordPress.Security.NonceVerification.Missing
    $value = isset( $_POST[ $name ] ) ? sanitize_email( wp_unslash( $_POST[ $name ] ) ) : '';

    if ( '' === trim( $value ) && ! $tag->is_required() ) {
        return $result;
    }

    $error = gi_validate_strict_email_address( $value );
    if ( '' !== $error ) {
        $result->invalidate( $tag, $error );
    }

    return $result;
}
add_filter( 'wpcf7_validate_email', 'gi_cf7_validate_email_callback', 20, 2 );
add_filter( 'wpcf7_validate_email*', 'gi_cf7_validate_email_callback', 20, 2 );

/**
 * Elementor Pro Form Widget — Server-Side Phone & Email Validation
 */
add_action( 'elementor_pro/forms/validation/tel', function ( $field, $record, $ajax_handler ) {
    $val = trim( (string) $field['value'] );
    if ( '' === $val && empty( $field['required'] ) ) {
        return;
    }
    $error = gi_validate_indian_mobile_number( $val );
    if ( '' !== $error ) {
        $ajax_handler->add_error( $field['id'], $error );
    }
}, 10, 3 );

add_action( 'elementor_pro/forms/validation/email', function ( $field, $record, $ajax_handler ) {
    $val = trim( (string) $field['value'] );
    if ( '' === $val && empty( $field['required'] ) ) {
        return;
    }
    $error = gi_validate_strict_email_address( $val );
    if ( '' !== $error ) {
        $ajax_handler->add_error( $field['id'], $error );
    }
}, 10, 3 );
