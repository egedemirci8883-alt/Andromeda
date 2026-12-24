module frame_packer (
    input  wire               clk,
    input  wire               rst,
    input  wire               start,
    input  wire [1:0]         track_id,
    input  wire signed [15:0] pos_x,
    input  wire signed [15:0] pos_y,
    input  wire [15:0]        mag,
    output reg                busy,
    output reg                tx_valid,
    output reg  [7:0]         tx_byte,
    output reg                tx_last
);

    reg [3:0]         idx;
    reg [15:0]        crc_r;
    reg [1:0]         track_id_r;
    reg signed [15:0] pos_x_r;
    reg signed [15:0] pos_y_r;
    reg [15:0]        mag_r;

    reg [7:0] cur_byte;

    function [15:0] crc16_byte;
        input [15:0] crc_in;
        input [7:0]  data_in;
        integer i;
        reg [15:0] c;
        begin
            c = crc_in;
            for (i = 7; i >= 0; i = i - 1) begin
                if (c[15] ^ data_in[i])
                    c = {c[14:0], 1'b0} ^ 16'h1021;
                else
                    c = {c[14:0], 1'b0};
            end
            crc16_byte = c;
        end
    endfunction

    always @* begin
        case (idx)
            4'd1:    cur_byte = 8'h5A;
            4'd2:    cur_byte = {6'd0, track_id_r};
            4'd3:    cur_byte = pos_x_r[15:8];
            4'd4:    cur_byte = pos_x_r[7:0];
            4'd5:    cur_byte = pos_y_r[15:8];
            4'd6:    cur_byte = pos_y_r[7:0];
            4'd7:    cur_byte = mag_r[15:8];
            4'd8:    cur_byte = mag_r[7:0];
            4'd9:    cur_byte = crc_r[15:8];
            4'd10:   cur_byte = crc_r[7:0];
            default: cur_byte = 8'h00;
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            busy       <= 1'b0;
            tx_valid   <= 1'b0;
            tx_byte    <= 8'd0;
            tx_last    <= 1'b0;
            idx        <= 4'd0;
            crc_r      <= 16'hFFFF;
            track_id_r <= 2'd0;
            pos_x_r    <= 16'sd0;
            pos_y_r    <= 16'sd0;
            mag_r      <= 16'd0;
        end else if (!busy) begin
            if (start) begin
                busy       <= 1'b1;
                track_id_r <= track_id;
                pos_x_r    <= pos_x;
                pos_y_r    <= pos_y;
                mag_r      <= mag;
                tx_valid   <= 1'b1;
                tx_byte    <= 8'hA5;
                tx_last    <= 1'b0;
                crc_r      <= crc16_byte(16'hFFFF, 8'hA5);
                idx        <= 4'd1;
            end else begin
                tx_valid <= 1'b0;
                tx_last  <= 1'b0;
            end
        end else begin
            if (idx <= 4'd8) begin
                tx_valid <= 1'b1;
                tx_byte  <= cur_byte;
                tx_last  <= 1'b0;
                crc_r    <= crc16_byte(crc_r, cur_byte);
                idx      <= idx + 4'd1;
            end else if (idx == 4'd9) begin
                tx_valid <= 1'b1;
                tx_byte  <= cur_byte;
                tx_last  <= 1'b0;
                idx      <= 4'd10;
            end else if (idx == 4'd10) begin
                tx_valid <= 1'b1;
                tx_byte  <= cur_byte;
                tx_last  <= 1'b1;
                idx      <= 4'd11;
            end else begin
                busy     <= 1'b0;
                tx_valid <= 1'b0;
                tx_last  <= 1'b0;
                idx      <= 4'd0;
            end
        end
    end

endmodule
